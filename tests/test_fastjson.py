"""The fast reader (fastjson) and the patcher built on it must behave exactly like the slow, strict reader they
replaced. `tests/reference_span.py` and `tests/reference_patch.py` are copies of that old code; these tests
compare the two on generated documents, damaged documents and generated patches. If they ever disagree, the old
code is the one that is right."""
import json
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster import fastjson, patch as new_patch  # noqa: E402
from rpg_story_adjuster.span import MAX_DEPTH, SpanParseError  # noqa: E402
from tests import reference_patch as old_patch, reference_span as old_span  # noqa: E402

WORDS = ["", "a", "show text", "[[[", "]}", "{\"x\":1}", "café", "日本語", "tab\there", "q\"uote",
         "back\\slash", "😀", "line\nbreak", "\u0007bell", "x" * 40]
NUMBERS = [0, 1, -1, 7, 1234567, -0.5, 1.0, 2.5e10, 1e-7, 123456789012345678901234567890]


def document(rng: random.Random, depth: int = 0):
    kind = rng.random()
    if depth >= 6 or kind < 0.35:
        return rng.choice([rng.choice(WORDS), rng.choice(NUMBERS), True, False, None, rng.randint(0, 999)])
    if kind < 0.7:
        return [document(rng, depth + 1) for _ in range(rng.randint(0, 5))]
    return {rng.choice(["id", "name", "list", "code", "pages", "k%d" % rng.randint(0, 9), "é"]) + str(i):
            document(rng, depth + 1) for i in range(rng.randint(0, 5))}


def render(rng: random.Random, value) -> bytes:
    style = rng.choice(["compact", "indent", "spaced"])
    if style == "compact":
        text = json.dumps(value, separators=(",", ":"), ensure_ascii=rng.random() < 0.5)
    elif style == "indent":
        text = json.dumps(value, indent=rng.choice([1, 2, 4]), ensure_ascii=rng.random() < 0.5)
    else:
        text = json.dumps(value, separators=(" , ", " : "), ensure_ascii=False)
    text = text.replace("\n", rng.choice(["\n", "\r\n"]))
    raw = ("\n \t" if rng.random() < 0.2 else "") + text + (" \r\n" if rng.random() < 0.3 else "")
    out = raw.encode("utf-8")
    return (old_span.BOM + out) if rng.random() < 0.25 else out


def paths_of(value, prefix=()):
    yield prefix
    if isinstance(value, dict):
        for k, v in value.items():
            yield from paths_of(v, prefix + (k,))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from paths_of(v, prefix + (i,))


def outcome(fn):
    try:
        return ("ok", fn())
    except (old_patch.PatchError, new_patch.PatchError) as e:
        return ("refused", str(e))


class SameReader(unittest.TestCase):
    def test_the_same_ranges_and_values_on_generated_documents(self):
        rng = random.Random(20261212)
        for n in range(400):
            raw = render(rng, document(rng))
            containers_old: dict = {}
            value_old, spans_old = old_span.parse_with_spans(raw, containers_old)
            value, text, base = fastjson.load(raw)
            self.assertEqual(value, value_old, n)
            every = list(paths_of(value_old))
            wanted = every + [("nothing",), (999,), ("id", 0)]
            got = fastjson.locate(text, base, wanted)
            for path in every:
                expected = containers_old.get(path) or spans_old.get(path)
                self.assertEqual(got.get(path), expected, (n, path, raw))
            self.assertEqual({p for p in got}, set(every), n)

    def test_a_few_paths_in_a_big_document_are_found_like_the_slow_reader_finds_them(self):
        rng = random.Random(7)
        big = {"events": [None] + [{"id": i, "pages": [{"list": [{"code": 1, "parameters": [i, "téxt"]}
                                                                  for _ in range(rng.randint(0, 4))]}]}
                                    for i in range(1, 60)]}
        raw = render(rng, big)
        containers: dict = {}
        _, spans = old_span.parse_with_spans(raw, containers)
        _, text, base = fastjson.load(raw)
        for _ in range(50):
            event = rng.randint(1, 59)
            paths = [("events", event, "pages", 0, "list"), ("events", event, "id"),
                     ("events", rng.randint(1, 59), "pages", 0, "list")]
            got = fastjson.locate(text, base, paths)
            for path in paths:
                self.assertEqual(got.get(path), containers.get(path) or spans.get(path))

    def test_the_same_documents_are_refused(self):
        rng = random.Random(99)
        damages = [
            lambda b: b[:len(b) // 2],                                         # cut off
            lambda b: b + b" 1",                                               # trailing data
            lambda b: b.replace(b"[", b"[,", 1),                               # bad syntax
            lambda b: b.replace(b'"', b'"\x01', 1),                            # a control character in a string
            lambda b: b.replace(b'"', b'"\\q', 1),                             # a bad escape
            lambda b: b.replace(b'"', b'"\xff', 1),                            # bad UTF-8
            lambda b: b.replace(b"0", b"NaN", 1),                              # not JSON
            lambda b: b.replace(b"1", b"Infinity", 1),
            lambda b: b.replace(b"1", b"01", 1),                               # a leading zero
            lambda b: b"",
            lambda b: b"[" * 70 + b"]" * 70,                                   # too deep for the reader
            lambda b: b"[" * 64 + b"]" * 64,                                   # exactly as deep as it takes
            lambda b: b"[" * 65 + b"]" * 65,
            lambda b: b"[" * 64 + b"1" + b"]" * 64,                            # a value inside the 64th container
            lambda b: b"[" * 63 + b'"x"' + b"]" * 63,                          # 63 deep with a value: fine
            lambda b: b"[" * 63 + b"{}" + b"]" * 63,                           # 64 brackets, the last one empty: fine
            lambda b: b"[" * 63 + b'{"a":1}' + b"]" * 63,                      # a value inside the 64th: refused
            lambda b: b"[" * 63 + b'{"a":' + b"[" * 3 + b"]" * 3 + b"}" + b"]" * 63,
            lambda b: b'{"a":1,"a":2}',                                        # a key twice
            lambda b: b'{"a":{"b":1,"c":2,"b":3}}',
            lambda b: b'["' + b"[" * 100 + b'"]',                              # brackets inside a string are no depth
            lambda b: b"[" * 20000,
            lambda b: b"[1" + b"9" * 5000 + b"]",                              # a whole number with far too many digits
        ]
        for n in range(300):
            raw = render(rng, document(rng))
            for damage in damages:
                bad = damage(raw)
                try:
                    old_span.parse_with_spans(bad)
                    slow = True
                except old_span.SpanParseError:
                    slow = False
                try:
                    fastjson.load(bad)
                    fast = True
                except SpanParseError:
                    fast = False
                self.assertEqual(fast, slow, (n, bad[:80]))


class SamePatches(unittest.TestCase):
    def test_patch_lists_gives_the_same_bytes_or_the_same_refusal(self):
        rng = random.Random(5)
        for n in range(300):
            value = document(rng)
            raw = render(rng, value)
            every = [p for p in paths_of(value) if isinstance(_at(value, p), list)]
            patches = []
            for path in rng.sample(every, min(len(every), rng.randint(0, 3))):
                old = _at(value, path)
                patches.append(old_patch.ListPatch(path, old, rng.choice([old, [], [1, "xé"], old + [None]])))
            if rng.random() < 0.15:
                patches.append(old_patch.ListPatch(("missing",), [], []))
            if rng.random() < 0.1 and patches:
                patches.append(old_patch.ListPatch(patches[0].path, [99], []))        # not what the file says
            new_patches = [new_patch.ListPatch(*p) for p in patches]
            self.same(lambda: old_patch.patch_lists(raw, patches), lambda: new_patch.patch_lists(raw, new_patches), n)

    def test_patch_ints_gives_the_same_bytes_or_the_same_refusal(self):
        rng = random.Random(6)
        for n in range(300):
            value = document(rng)
            raw = render(rng, value)
            ints = [p for p in paths_of(value) if type(_at(value, p)) is int]
            patches = []
            for path in rng.sample(ints, min(len(ints), rng.randint(0, 3))):
                old = _at(value, path)
                patches.append(old_patch.IntPatch(path, old, rng.choice([old, old + 1, -3, 2 ** 53, 40])))
            if rng.random() < 0.15:
                others = [p for p in paths_of(value) if type(_at(value, p)) is not int and p]
                if others:
                    patches.append(old_patch.IntPatch(rng.choice(others), 1, 2))        # not a whole number
            if rng.random() < 0.1:
                patches.append(old_patch.IntPatch(("missing",), 1, 2))
            new_patches = [new_patch.IntPatch(*p) for p in patches]
            self.same(lambda: old_patch.patch_ints(raw, patches), lambda: new_patch.patch_ints(raw, new_patches), n)

    def test_values_json_would_quietly_change_are_still_refused(self):
        raw = b'{"list":[]}'
        for new in ([(1, 2)], [{1: "a"}], [{"a": (1,)}], [float("nan")], [object()]):
            a = outcome(lambda: old_patch.patch_lists(raw, [old_patch.ListPatch(("list",), [], new)]))
            b = outcome(lambda: new_patch.patch_lists(raw, [new_patch.ListPatch(("list",), [], new)]))
            self.assertEqual(a[0], "refused", new)
            self.assertEqual(b[0], "refused", new)
            self.assertEqual(a[1], b[1], new)

    def same(self, old, new, n):
        a, b = outcome(old), outcome(new)
        self.assertEqual(a[0], b[0], (n, a, b))
        if a[0] == "ok":
            self.assertEqual(a[1], b[1], n)
        elif "cannot be read as JSON" not in a[1]:
            self.assertEqual(a[1], b[1], n)                     # the same words, unless the reader's own wording


def _at(value, path):
    for step in path:
        value = value[step]
    return value


class Speed(unittest.TestCase):
    def test_a_big_file_is_patched_in_a_fraction_of_a_second_per_megabyte(self):
        import time
        events = [None] + [{"id": i, "pages": [{"list": [{"code": 121, "indent": 0, "parameters": [i, i, 0]}
                                                         for _ in range(200)] + [{"code": 0, "indent": 0,
                                                                                  "parameters": []}]}]}
                           for i in range(1, 60)]
        raw = json.dumps({"events": events}, separators=(",", ":")).encode("utf-8")
        old = events[30]["pages"][0]["list"]
        patch = new_patch.ListPatch(("events", 30, "pages", 0, "list"), old, old[:100])
        started = time.monotonic()
        out = new_patch.patch_lists(raw, [patch])
        seconds = time.monotonic() - started
        self.assertNotEqual(out, raw)
        self.assertLess(seconds / (len(raw) / 1e6), 1.0, f"{seconds:.2f}s for {len(raw) / 1e6:.1f} MB")


if __name__ == "__main__":
    unittest.main()
