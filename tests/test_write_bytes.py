"""`gvoice.fsutil.write_bytes`: the one atomic write of bytes (orders and engine use it)."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from grun import fsutil as grun_fsutil
from gvoice import engine, fsutil, orders


class WriteBytesTests(unittest.TestCase):
    def test_it_writes_whole_and_leaves_no_temporary(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "a" / "x.wav"
            fsutil.write_bytes(target, b"abc")
            self.assertEqual(target.read_bytes(), b"abc")
            self.assertEqual([p.name for p in target.parent.iterdir()], ["x.wav"])

    def test_it_syncs_the_folder_after_the_rename(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(grun_fsutil, "_fsync_dir") as sync:
                fsutil.write_bytes(Path(tmp) / "x.wav", b"abc")
            sync.assert_called_once_with(Path(tmp))

    def test_orders_and_engine_have_no_copy_of_their_own(self):
        self.assertFalse(hasattr(orders, "_write_bytes"))
        self.assertFalse(hasattr(engine, "_write_atomic"))


if __name__ == "__main__":
    unittest.main()
