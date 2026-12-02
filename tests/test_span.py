import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster.span import BOM, MAX_DEPTH, SpanParseError, parse_with_spans  # noqa: E402
from tests.fixtures import BRANCH_VAR, MAP_LAYOUT  # noqa: E402


class SpanTests(unittest.TestCase):
    def test_value_is_what_json_loads_gives(self):
        value, _ = parse_with_spans(MAP_LAYOUT)
        self.assertEqual(value, json.loads(MAP_LAYOUT.decode("utf-8")))

    def test_spans_point_at_the_text_of_each_scalar(self):
        raw = b'{"a":1,"b":[10,-20,3.5,1e2],"c":true,"d":null,"e":"hi"}'
        _, spans = parse_with_spans(raw)
        text = {path: raw[s.start:s.end] for path, s in spans.items()}
        self.assertEqual(text, {("a",): b"1", ("b", 0): b"10", ("b", 1): b"-20", ("b", 2): b"3.5",
                                ("b", 3): b"1e2", ("c",): b"true", ("d",): b"null", ("e",): b"hi"})
        self.assertEqual({p: s.kind for p, s in spans.items()},
                         {("a",): "int", ("b", 0): "int", ("b", 1): "int", ("b", 2): "float",
                          ("b", 3): "float", ("c",): "bool", ("d",): "null", ("e",): "string"})

    def test_real_layout(self):
        _, spans = parse_with_spans(MAP_LAYOUT)
        s = spans[BRANCH_VAR]
        self.assertEqual(MAP_LAYOUT[s.start:s.end], b"4")

    def test_strings_are_unescaped_like_json(self):
        value, spans = parse_with_spans(b'{"a":"x\\"y\\\\ \\u00e9 \xc3\xa9"}')
        self.assertEqual(value, {"a": 'x"y\\ é é'})
        self.assertEqual(spans[("a",)].kind, "string")

    def test_a_number_inside_a_string_is_a_string(self):
        _, spans = parse_with_spans(b'{"a":"123"}')
        self.assertEqual(spans[("a",)].kind, "string")

    def test_every_kind_of_whitespace_and_line_ending(self):
        for nl in (b"\n", b"\r\n"):
            raw = b'{' + nl + b' "a" : [ 1 , 2 ] ,\t' + nl + b'"b":{ } }' + nl
            value, spans = parse_with_spans(raw)
            self.assertEqual(value, {"a": [1, 2], "b": {}})
            s = spans[("a", 1)]
            self.assertEqual(raw[s.start:s.end], b"2")

    def test_byte_order_mark_is_accepted_and_offsets_count_from_the_file_start(self):
        raw = BOM + b'{"a":7}'
        value, spans = parse_with_spans(raw)
        self.assertEqual(value, {"a": 7})
        s = spans[("a",)]
        self.assertEqual(raw[s.start:s.end], b"7")

    def test_top_level_list_and_scalar(self):
        self.assertEqual(parse_with_spans(b"[null,1]")[0], [None, 1])
        self.assertEqual(parse_with_spans(b" 5 ")[0], 5)

    def test_empty_containers(self):
        self.assertEqual(parse_with_spans(b'{"a":[],"b":{}}')[0], {"a": [], "b": {}})

    def test_a_whole_number_of_thousands_of_digits_is_refused_not_a_crash(self):
        with self.assertRaisesRegex(SpanParseError, "too many digits"):
            parse_with_spans(b"[" + b"9" * 5000 + b"]")

    def test_large_whole_numbers_stay_exact(self):
        value, _ = parse_with_spans(b"[123456789012345678901234567890]")
        self.assertEqual(value, [123456789012345678901234567890])


class RefusalTests(unittest.TestCase):
    BAD = [
        b"", b"   ", b"{", b"[1,]", b"[,1]", b'{"a":1,}', b'{"a" 1}', b'{a:1}', b"[1 2]", b"[1}", b'{"a":1]',
        b'{"a":1} x', b"01", b"-", b"1.", b".5", b"+1", b"1e", b"NaN", b"Infinity", b"-Infinity",
        b"tru", b"nul", b"trueX", b"[true1]", b"'a'", b'"abc', b'"a\\qb"', b'"a\nb"', b'"\xff"',
        b'{"a":1,"a":2}', b'{"a":{"x":1,"x":1}}', b"[1,2", b'{"a":', b"\xef\xbb",
    ]

    def test_bad_input_raises_span_parse_error_and_nothing_else(self):
        for raw in self.BAD:
            with self.subTest(raw=raw):
                with self.assertRaises(SpanParseError):
                    parse_with_spans(raw)

    def test_only_duplicate_keys_are_refused_beyond_what_json_loads_refuses(self):
        accepted_by_json = []
        for raw in self.BAD:
            try:
                json.loads(raw.decode("utf-8"))
            except ValueError:
                continue
            accepted_by_json.append(raw)
        # Python's json also takes NaN and Infinity, which are not JSON; the strict reader refuses those too.
        self.assertEqual(accepted_by_json, [b'NaN', b'Infinity', b'-Infinity', b'{"a":1,"a":2}', b'{"a":{"x":1,"x":1}}'])

    def test_duplicate_keys_are_named(self):
        with self.assertRaisesRegex(SpanParseError, "appears twice"):
            parse_with_spans(b'{"id":1,"id":2}')

    def test_nesting_limit(self):
        ok = b"[" * MAX_DEPTH + b"]" * MAX_DEPTH
        parse_with_spans(ok)
        too_deep = b"[" * (MAX_DEPTH + 1) + b"]" * (MAX_DEPTH + 1)
        with self.assertRaisesRegex(SpanParseError, "nesting"):
            parse_with_spans(too_deep)
        with self.assertRaises(SpanParseError):
            parse_with_spans(b"[" * 100000)

    def test_message_names_the_byte(self):
        with self.assertRaisesRegex(SpanParseError, "byte 5"):
            parse_with_spans(b'{"a":@}')


class ContainerTests(unittest.TestCase):
    def test_arrays_and_objects_report_their_byte_ranges_on_request(self):
        raw = b'{"a":[1, 2],"b":{},"c":[],"d":{"e":[{"f":null}]}}'
        containers = {}
        value, spans = parse_with_spans(raw, containers)
        text = {path: raw[s.start:s.end] for path, s in containers.items()}
        self.assertEqual(text[()], raw)
        self.assertEqual(text[("a",)], b"[1, 2]")
        self.assertEqual(text[("b",)], b"{}")
        self.assertEqual(text[("c",)], b"[]")
        self.assertEqual(text[("d", "e")], b'[{"f":null}]')
        self.assertEqual(text[("d", "e", 0)], b'{"f":null}')
        self.assertEqual({s.kind for s in containers.values()}, {"array", "object"})
        self.assertEqual(containers[("a",)].kind, "array")
        self.assertNotIn(("a", 0), containers)               # scalars stay in `spans`
        self.assertEqual(value, json.loads(raw))

    def test_without_the_argument_nothing_changes(self):
        self.assertEqual(parse_with_spans(MAP_LAYOUT)[1], parse_with_spans(MAP_LAYOUT, {})[1])

    def test_ranges_count_from_the_first_byte_after_a_bom(self):
        raw = BOM + b'{"a":[1]}'
        containers = {}
        parse_with_spans(raw, containers)
        self.assertEqual(raw[containers[("a",)].start:containers[("a",)].end], b"[1]")
        self.assertEqual(containers[()].start, len(BOM))

    def test_every_list_of_the_sample_map_is_its_compact_serialisation(self):
        containers = {}
        value, _ = parse_with_spans(MAP_LAYOUT, containers)
        span = containers[("events", 1, "pages", 0, "list")]
        text = MAP_LAYOUT[span.start:span.end]
        self.assertEqual(text, json.dumps(value["events"][1]["pages"][0]["list"], separators=(",", ":"),
                                          ensure_ascii=False).encode("utf-8"))                   # gate R1


if __name__ == "__main__":
    unittest.main()
