import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_window import settings, viewsettings  # noqa: E402
from rpg_story_window.viewsettings import View  # noqa: E402


class ViewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        before = os.environ.get("RPGSA_CONFIG")
        os.environ["RPGSA_CONFIG"] = self.tmp.name
        self.addCleanup(lambda: os.environ.pop("RPGSA_CONFIG") if before is None else os.environ.update(RPGSA_CONFIG=before))

    def test_default_is_the_systems(self):
        self.assertEqual(View(), View("auto", "", 0, False, False))
        self.assertEqual(viewsettings.load(), View())

    def test_changed_checks_every_value_and_keeps_the_old_one_for_a_bad_one(self):
        view = View().changed(theme="dark", font_family=" Consolas ", font_size=14, wrap=True, numbers=True)
        self.assertEqual(view, View("dark", "Consolas", 14, True, True))
        bad = view.changed(theme="purple", font_family=5, font_size="big", wrap="yes", numbers=None, nonsense=1)
        self.assertEqual(bad, view)

    def test_sizes_are_held_between_the_least_and_the_most(self):
        self.assertEqual([viewsettings.clamp_size(n) for n in (0, -3, 1, 6, 12, 40, 500, "x", None, 12.7)],
                         [0, 0, 6, 6, 12, 40, 40, 0, 0, 12])
        self.assertEqual(View().changed(font_size=True).font_size, 0)          # a boolean is not a size

    def test_infinite_nan_negative_and_huge_sizes_cannot_stop_the_start(self):
        for bad in (float("inf"), float("-inf"), float("nan"), -3, -0.5):
            self.assertEqual(View(font_size=14).changed(font_size=bad).font_size, 14, bad)   # a bad value keeps the old
        self.assertEqual(viewsettings.clamp_size(float("inf")), 0)
        self.assertEqual(View().changed(font_size=10 ** 400).font_size, viewsettings.MAX_SIZE)   # a huge whole number
        settings.save({"font_size": float("inf")})
        self.assertEqual(viewsettings.load(), View())
        (Path(self.tmp.name) / "window.json").write_text('{"font_size": 1e999}', encoding="utf-8")
        self.assertEqual(viewsettings.load(), View())

    def test_zoom_starts_from_the_systems_size_and_stops_at_the_ends(self):
        self.assertEqual(viewsettings.zoomed(0, 1, 10), 11)
        self.assertEqual(viewsettings.zoomed(12, -1, 10), 11)
        self.assertEqual(viewsettings.zoomed(6, -1, 10), 6)
        self.assertEqual(viewsettings.zoomed(40, 1, 10), 40)

    def test_remember_writes_only_what_changed_and_keeps_the_rest_of_the_file(self):
        settings.put("external_editor", "x.exe")
        before = View()
        after = before.changed(theme="dark", wrap=True)
        self.assertTrue(viewsettings.remember(before, after))
        self.assertEqual(settings.get("external_editor"), "x.exe")
        self.assertEqual(sorted(k for k in settings.load() if k != "external_editor"), ["editor_theme", "wrap"])
        self.assertEqual(viewsettings.load(), after)

    def test_a_damaged_value_in_the_file_is_the_default_for_that_key_only(self):
        settings.save({"editor_theme": "dark", "font_size": "huge", "wrap": 3, "numbers": True})
        self.assertEqual(viewsettings.load(), View("dark", "", 0, False, True))

    def test_remember_says_false_when_the_file_cannot_be_written(self):
        blocker = Path(self.tmp.name) / "blocker"
        blocker.write_text("x", encoding="utf-8")
        os.environ["RPGSA_CONFIG"] = str(blocker / "inner")
        self.assertFalse(viewsettings.remember(View(), View().changed(wrap=True)))


if __name__ == "__main__":
    unittest.main()
