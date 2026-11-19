"""Windows reader without FILE_SHARE_DELETE must not kill a checkpoint."""
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from data_pipeline.state import atomic_write, REPLACE_RETRY_DELAYS_SECONDS

RELEASE_DELAY_SECONDS = 0.15


@unittest.skipUnless(os.name == "nt", "Windows file sharing semantics")
class CheckpointSharingTests(unittest.TestCase):
    def test_persistent_permission_failure_preserves_previous_checkpoint(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as directory:
            path = Path(directory) / "progress.json"
            path.write_bytes(b"old")
            error = PermissionError("persistent denial")
            error.winerror = 5
            with patch("data_pipeline.state.os.replace", side_effect=error) as replace, \
                    patch("data_pipeline.state.time.sleep"):
                with self.assertRaises(PermissionError):
                    atomic_write(path, lambda stream: stream.write(b"new"))
            self.assertEqual(replace.call_count, len(REPLACE_RETRY_DELAYS_SECONDS) + 1)
            self.assertEqual(path.read_bytes(), b"old")
            self.assertEqual(list(Path(directory).glob("*.tmp")), [])

    def test_reader_releases_target_during_bounded_retry(self):
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                      wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
        kernel.CreateFileW.restype = wintypes.HANDLE
        kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as directory:
            path = Path(directory) / "progress.json"
            path.write_bytes(b"old")
            handle = kernel.CreateFileW(str(path), 0x80000000, 1, None, 3, 0x80, None)
            self.assertNotEqual(handle, ctypes.c_void_p(-1).value)
            timer = threading.Timer(RELEASE_DELAY_SECONDS, lambda: kernel.CloseHandle(handle))
            timer.start()
            try:
                atomic_write(path, lambda stream: stream.write(b"new"))
            finally:
                timer.join()
            self.assertEqual(path.read_bytes(), b"new")
