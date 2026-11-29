import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster import jsonio  # noqa: E402
from rpg_story_adjuster.jsonio import WriteError, patch_file, write_atomic  # noqa: E402
from rpg_story_adjuster.patch import IntPatch, PatchError  # noqa: E402
from tests.fixtures import BRANCH_VAR, MAP_LAYOUT  # noqa: E402


class FileTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.path = self.dir / "Map001.json"
        self.path.write_bytes(MAP_LAYOUT)

    def leftovers(self):
        return sorted(p.name for p in self.dir.iterdir())

    def test_patch_file_changes_only_the_number(self):
        self.assertTrue(patch_file(self.path, [IntPatch(BRANCH_VAR, 4, 47)]))
        self.assertEqual(self.path.read_bytes(), MAP_LAYOUT.replace(b"[1,4,0,10,1]", b"[1,47,0,10,1]"))
        self.assertEqual(self.leftovers(), ["Map001.json"])

    def test_nothing_to_change_does_not_write(self):
        before = self.path.stat().st_mtime_ns
        self.assertFalse(patch_file(self.path, []))
        self.assertFalse(patch_file(self.path, [IntPatch(BRANCH_VAR, 4, 4)]))
        self.assertEqual(self.path.stat().st_mtime_ns, before)

    def test_a_refused_patch_leaves_the_file_alone(self):
        with self.assertRaises(PatchError):
            patch_file(self.path, [IntPatch(BRANCH_VAR, 5, 47)])
        self.assertEqual(self.path.read_bytes(), MAP_LAYOUT)
        self.assertEqual(self.leftovers(), ["Map001.json"])

    def test_a_failed_write_leaves_the_original_and_no_temporary_file(self):
        with mock.patch.object(jsonio.os, "replace", side_effect=PermissionError(13, "Permission denied")):
            with self.assertRaisesRegex(WriteError, "Map001.json could not be written.*not changed.*Close the game"):
                write_atomic(self.path, b"{}")
        self.assertEqual(self.path.read_bytes(), MAP_LAYOUT)
        self.assertEqual(self.leftovers(), ["Map001.json"])

    def test_a_failure_while_writing_the_temporary_file(self):
        with mock.patch.object(jsonio.os, "fsync", side_effect=OSError(28, "No space left on device")):
            with self.assertRaises(WriteError):
                write_atomic(self.path, b"{}")
        self.assertEqual(self.path.read_bytes(), MAP_LAYOUT)
        self.assertEqual(self.leftovers(), ["Map001.json"])

    def test_write_error_is_an_oserror_for_callers_that_catch_those(self):
        self.assertTrue(issubclass(WriteError, OSError))

    @unittest.skipIf(os.name == "nt", "POSIX permission bits")
    def test_permissions_are_kept(self):
        self.path.chmod(0o640)
        patch_file(self.path, [IntPatch(BRANCH_VAR, 4, 9)])
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o640)

    def test_bytes_are_written_as_given(self):
        data = b"\xef\xbb\xbf{\r\n}\r\n"
        write_atomic(self.path, data)
        self.assertEqual(self.path.read_bytes(), data)


if __name__ == "__main__":
    unittest.main()
