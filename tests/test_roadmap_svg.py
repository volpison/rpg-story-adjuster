import importlib.util
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_spec = importlib.util.spec_from_file_location("make_roadmap_svg", ROOT / "scripts" / "make_roadmap_svg.py")
make = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(make)

SAMPLE = """# Roadmap

## The road, in one picture

```
 Phase 0  foundations ............ table, patching          done
 Phase 1  read ................... scanner & "where?"
 Phase 2  write .................. apply
```

## Phase 0 — Foundations (done)
- [x] one
- [X] two

---

## Phase 1 — Read
- [x] records
- [ ] scanner
  - [ ] a nested line is not a step
- [ ] report

## Phase 2 — Write

- [ ] apply

## Brainstorm
- [ ] not a phase
"""


class ParseTests(unittest.TestCase):
    def test_summaries_and_boxes(self):
        self.assertEqual(make.parse(SAMPLE), [
            (0, "foundations", "table, patching", 2, 2),
            (1, "read", 'scanner & "where?"', 1, 3),
            (2, "write", "apply", 0, 1),
        ])

    def test_status_is_derived_from_the_boxes(self):
        self.assertEqual(make.statuses(make.parse(SAMPLE)), ["done", "now", "later"])

    def test_a_phase_without_boxes_is_never_done(self):
        self.assertEqual(make.statuses([(0, "a", "x", 0, 0), (1, "b", "y", 0, 0)]), ["now", "later"])

    def test_everything_done(self):
        self.assertEqual(make.statuses([(0, "a", "x", 1, 1), (1, "b", "y", 2, 2)]), ["done", "done"])

    def test_a_roadmap_without_the_picture_block_is_refused_in_plain_words(self):
        with self.assertRaisesRegex(make.RoadmapError, "no phase summary lines"):
            make.parse("## Phase 1 — x\n- [ ] a\n")

    def test_a_phase_in_only_one_place_is_refused(self):
        with self.assertRaisesRegex(make.RoadmapError, r"\[2\].*not both"):
            make.parse(SAMPLE.replace("## Phase 2 — Write", "## Write"))

    def test_windows_line_endings(self):
        self.assertEqual(make.parse(SAMPLE.replace("\n", "\r\n")), make.parse(SAMPLE))


class RenderTests(unittest.TestCase):
    def test_the_picture_is_well_formed_and_escapes_text(self):
        svg = make.build(SAMPLE)
        root = ET.fromstring(svg)
        text = "".join(root.itertext())
        self.assertIn('scanner & "where?"', text)
        self.assertIn("1 of 3 steps", text)
        self.assertIn("2 of 2 steps", text)
        self.assertIn("0 of 1 steps", text)

    def test_the_description_names_every_phase_for_screen_readers(self):
        svg = make.build(SAMPLE)
        self.assertIn("1 of 3 phases done", svg)
        self.assertIn("Phase 1, read: now, 1 of 3 steps.", svg)

    def test_the_same_roadmap_always_gives_the_same_picture(self):
        self.assertEqual(make.build(SAMPLE), make.build(SAMPLE))


class CommittedPictureTests(unittest.TestCase):
    def test_docs_roadmap_svg_matches_roadmap_md(self):
        """The check that keeps the picture honest: tick a box in ROADMAP.md without running
        `python scripts/make_roadmap_svg.py` and this fails."""
        expected = make.build((ROOT / "ROADMAP.md").read_text(encoding="utf-8"))
        current = (ROOT / "docs" / "roadmap.svg").read_text(encoding="utf-8")
        self.assertTrue(current == expected,
                        "docs/roadmap.svg is out of date. Run: python scripts/make_roadmap_svg.py")


if __name__ == "__main__":
    unittest.main()
