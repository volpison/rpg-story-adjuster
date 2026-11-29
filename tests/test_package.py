"""The package imports and carries a version that scripts/version.mjs can keep equal to the release tag."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import rpg_story_adjuster  # noqa: E402


class PackageTests(unittest.TestCase):
    def test_version_is_semver(self):
        self.assertRegex(rpg_story_adjuster.__version__, r"^\d+\.\d+\.\d+$")


if __name__ == "__main__":
    unittest.main()
