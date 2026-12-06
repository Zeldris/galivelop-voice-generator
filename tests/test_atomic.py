import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gvoice import atomic


class WriteBytesTest(unittest.TestCase):
    def test_writes_whole_file_and_syncs_the_folder(self):
        with tempfile.TemporaryDirectory() as d:
            target = Path(d) / "sub" / "a.bin"
            with mock.patch("gvoice.atomic.fsutil._fsync_dir") as sync:
                atomic.write_bytes(target, b"abc")
            self.assertEqual(target.read_bytes(), b"abc")
            sync.assert_called_once_with(target.parent)
            self.assertEqual(os.listdir(target.parent), ["a.bin"])

    def test_failure_leaves_no_temp_and_keeps_the_old_file(self):
        with tempfile.TemporaryDirectory() as d:
            target = Path(d) / "a.bin"
            target.write_bytes(b"old")
            with mock.patch("gvoice.atomic.os.replace", side_effect=OSError("boom")):
                with self.assertRaisesRegex(OSError, "boom"):
                    atomic.write_bytes(target, b"new")
            self.assertEqual(target.read_bytes(), b"old")
            self.assertEqual(os.listdir(d), ["a.bin"])


if __name__ == "__main__":
    unittest.main()
