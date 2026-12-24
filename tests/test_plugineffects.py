"""The plugin effects file: parse_plugin_effects (pure) and read_plugin_effects (the one reader)."""
import json
import tempfile
import unittest
from pathlib import Path

from rpg_story_adjuster import plugineffects as pe


def good(**changes):
    data = {"file_type": pe.FILE_TYPE, "schema_version": 1, "min_reader_version": 1, "plugins": {
        "Choice": {"commands": {"set": {"touches": []}, "reset": {"touches": ["switches"], "note": "n"},
                                "unsure": {}}},
        "Pics": {"commands": {"erase": {"touches": ["pictures", "pictures"]}, "*": {"touches": ["pictures", "scene"]}}},
    }}
    data.update(changes)
    return json.dumps(data)


class ParseTests(unittest.TestCase):
    def test_a_good_file(self):
        effects = pe.parse_plugin_effects(good())
        self.assertEqual(effects.touches("Choice", "set"), frozenset())
        self.assertEqual(effects.touches("Choice", "reset"), frozenset({"switches"}))
        self.assertEqual(effects.touches("Pics", "erase"), frozenset({"pictures"}))
        self.assertEqual(effects.notes[("Choice", "reset")], "n")

    def test_what_the_file_does_not_say_is_unknown(self):
        effects = pe.parse_plugin_effects(good())
        self.assertIsNone(effects.touches("Choice", "unsure"))      # named, no touches: unknown, not "*"
        self.assertIsNone(effects.touches("Choice", "other"))       # no "*" for this plugin
        self.assertIsNone(effects.touches("Nobody", "set"))
        self.assertEqual(effects.touches("Pics", "anything"), frozenset({"pictures", "scene"}))   # "*"
        self.assertEqual(effects.count(), 4)                         # set, reset, erase, "*"

    def test_a_named_command_with_no_touches_does_not_fall_back_to_the_star(self):
        text = json.dumps({"file_type": pe.FILE_TYPE, "schema_version": 1, "plugins": {
            "P": {"commands": {"a": {}, "*": {"touches": []}}}}})
        effects = pe.parse_plugin_effects(text)
        self.assertIsNone(effects.touches("P", "a"))
        self.assertEqual(effects.touches("P", "b"), frozenset())

    def test_an_unknown_word_is_an_error_that_names_it(self):
        text = good(plugins={"P": {"commands": {"c": {"touches": ["audio"]}}}})
        with self.assertRaises(pe.EffectsError) as ctx:
            pe.parse_plugin_effects(text)
        message = str(ctx.exception)
        self.assertIn("'audio'", message)
        self.assertIn("'c'", message)
        self.assertIn("'P'", message)
        self.assertIn("pictures, switches", message)

    def test_a_newer_file_is_refused_plainly(self):
        with self.assertRaises(pe.EffectsError) as ctx:
            pe.parse_plugin_effects(good(schema_version=2, min_reader_version=2))
        self.assertIn("newer version", str(ctx.exception))
        self.assertIn("Update the tool", str(ctx.exception))

    def test_a_newer_schema_that_an_older_reader_may_read_is_accepted(self):
        effects = pe.parse_plugin_effects(good(schema_version=2, min_reader_version=1))
        self.assertEqual(effects.touches("Choice", "set"), frozenset())

    def test_foreign_or_damaged_files_are_refused(self):
        for text in ("not json", "[]", "{}", json.dumps({"file_type": "something-else"}),
                     good(schema_version="1"), good(schema_version=True), good(min_reader_version=0),
                     good(plugins=[]), good(plugins={"P": 5}), good(plugins={"P": {"commands": []}}),
                     good(plugins={"P": {"commands": {"c": 3}}}),
                     good(plugins={"P": {"commands": {"c": {"touches": "pictures"}}}}),
                     good(plugins={"P": {"commands": {"c": {"touches": [1]}}}}),
                     good(plugins={"P": {"commands": {"c": {"note": 5}}}})):
            with self.subTest(text=text[:60]), self.assertRaises(pe.EffectsError):
                pe.parse_plugin_effects(text)

    def test_a_name_written_twice_is_refused(self):
        text = ('{"file_type": "%s", "schema_version": 1, "plugins": {"P": {"commands": {}}, "P": {"commands": {}}}}'
                % pe.FILE_TYPE)
        with self.assertRaises(pe.EffectsError) as ctx:
            pe.parse_plugin_effects(text)
        self.assertIn("written twice", str(ctx.exception))

    def test_a_very_deep_file_is_refused_not_a_crash(self):
        with self.assertRaises(pe.EffectsError):
            pe.parse_plugin_effects("[" * 200000 + "]" * 200000)

    def test_unknown_fields_are_allowed(self):
        text = good(extra={"a": 1}, plugins={"P": {"commands": {"c": {"touches": [], "future": True}}, "x": 1}})
        self.assertEqual(pe.parse_plugin_effects(text).touches("P", "c"), frozenset())

    def test_an_empty_plugins_part_is_a_valid_file_that_says_nothing(self):
        text = json.dumps({"file_type": pe.FILE_TYPE, "schema_version": 1})
        effects = pe.parse_plugin_effects(text)
        self.assertEqual(effects.count(), 0)
        self.assertIsNone(effects.touches("P", "c"))

    def test_the_error_names_where_it_was_read_from(self):
        with self.assertRaises(pe.EffectsError) as ctx:
            pe.parse_plugin_effects("nope", "The plugin effects file my.json")
        self.assertTrue(str(ctx.exception).startswith("The plugin effects file my.json is not valid JSON"))


class ReadTests(unittest.TestCase):
    def test_nothing_found_is_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(pe.read_plugin_effects(Path(tmp)))

    def test_the_fixed_file_in_the_project_folder_is_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / pe.FILE_NAME).write_text(good(), encoding="utf-8")
            effects, path = pe.read_plugin_effects(Path(tmp))
            self.assertEqual(path, Path(tmp) / pe.FILE_NAME)
            self.assertEqual(effects.touches("Choice", "set"), frozenset())

    def test_a_file_with_a_byte_order_mark_is_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / pe.FILE_NAME).write_text(good(), encoding="utf-8-sig")
            self.assertIsNotNone(pe.read_plugin_effects(Path(tmp)))

    def test_the_explicit_file_is_the_only_one_looked_at(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / pe.FILE_NAME).write_text("broken", encoding="utf-8")
            other = Path(tmp) / "mine.json"
            other.write_text(good(), encoding="utf-8")
            _, path = pe.read_plugin_effects(Path(tmp), other)
            self.assertEqual(path, other)

    def test_a_missing_explicit_file_is_an_error_not_none(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(pe.EffectsError) as ctx:
            pe.read_plugin_effects(Path(tmp), Path(tmp) / "nope.json")
        self.assertIn("not a file", str(ctx.exception))

    def test_a_broken_file_that_is_found_stops_with_its_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / pe.FILE_NAME).write_text("{", encoding="utf-8")
            with self.assertRaises(pe.EffectsError) as ctx:
                pe.read_plugin_effects(Path(tmp))
            self.assertIn(pe.FILE_NAME, str(ctx.exception))

    def test_a_file_that_is_not_text_or_a_folder_of_that_name_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / pe.FILE_NAME
            path.write_bytes(b"\xff\xfe\x00bad")
            with self.assertRaises(pe.EffectsError):
                pe.read_plugin_effects(Path(tmp))
            path.unlink()
            path.mkdir()
            with self.assertRaises(pe.EffectsError):
                pe.read_plugin_effects(Path(tmp))

    def test_a_huge_file_is_refused_before_it_is_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / pe.FILE_NAME
            path.write_bytes(b" " * (pe.MAX_BYTES + 1))
            with self.assertRaises(pe.EffectsError) as ctx:
                pe.read_plugin_effects(Path(tmp))
            self.assertIn("too much", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
