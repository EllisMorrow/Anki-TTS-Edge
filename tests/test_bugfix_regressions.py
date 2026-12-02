import asyncio
import atexit
import ctypes
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parents[1]
APP_ROOT = PROJECT_ROOT / "Anki-TTS-Flet"
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

_ORIGINAL_APPDATA = os.environ.get("APPDATA")
_ISOLATED_APPDATA = tempfile.TemporaryDirectory()
os.environ["APPDATA"] = _ISOLATED_APPDATA.name

import win32con  # noqa: E402
from core import audio_gen, clipboard, files  # noqa: E402
from core.alignment import AlignmentEngine  # noqa: E402
from utils.i18n import I18nManager  # noqa: E402


@atexit.register
def _cleanup_isolated_appdata():
    for handler in list(clipboard.logger.handlers):
        try:
            handler.close()
        except Exception:
            pass
        clipboard.logger.removeHandler(handler)
    if _ORIGINAL_APPDATA is None:
        os.environ.pop("APPDATA", None)
    else:
        os.environ["APPDATA"] = _ORIGINAL_APPDATA
    _ISOLATED_APPDATA.cleanup()


class FakeWin32Clipboard:
    """In-memory clipboard simulator supporting bitmap/DIB auto-synthesis and custom formats."""

    def __init__(self, initial_data=None, synthesized_dib=None):
        self.data = dict(initial_data or {})
        self.synthesized_dib = synthesized_dib
        self.opened = False
        self.registered = {"HTML Format": 0xC001, "PNG": 0xC002}

    def OpenClipboard(self):
        self.opened = True

    def CloseClipboard(self):
        self.opened = False

    def EmptyClipboard(self):
        self.data.clear()
        self.synthesized_dib = None

    def RegisterClipboardFormat(self, name):
        if name not in self.registered:
            self.registered[name] = 0xC010 + len(self.registered)
        return self.registered[name]

    def GetClipboardFormatName(self, fmt):
        for name, fid in self.registered.items():
            if fid == fmt:
                return name
        raise KeyError(fmt)

    def EnumClipboardFormats(self, fmt):
        keys = list(self.data.keys())
        if fmt == 0:
            return keys[0] if keys else 0
        idx = keys.index(fmt)
        return keys[idx + 1] if idx + 1 < len(keys) else 0

    def IsClipboardFormatAvailable(self, fmt):
        if fmt in self.data:
            return True
        if fmt == win32con.CF_DIB and win32con.CF_BITMAP in self.data and self.synthesized_dib is not None:
            return True
        return False

    def GetClipboardData(self, fmt):
        if fmt in self.data:
            return self.data[fmt]
        if fmt == win32con.CF_DIB and win32con.CF_BITMAP in self.data and self.synthesized_dib is not None:
            return self.synthesized_dib
        raise KeyError(fmt)

    def SetClipboardData(self, fmt, payload):
        self.data[fmt] = payload
        # Windows synthesizes CF_BITMAP whenever CF_DIB is placed on the clipboard.
        if fmt in (win32con.CF_DIB, getattr(win32con, "CF_DIBV5", 17)):
            self.data[win32con.CF_BITMAP] = 999


class ClipboardSnapshotTests(unittest.TestCase):
    def test_bitmap_clipboard_is_preserved_via_dib_across_capture_and_restore(self):
        fake = FakeWin32Clipboard(
            initial_data={win32con.CF_BITMAP: 12345},
            synthesized_dib=b"DIB-IMAGE-BYTES",
        )
        with mock.patch.object(files, "win32clipboard", fake):
            snapshot = files.capture_clipboard_snapshot()
            self.assertTrue(snapshot["complete"])
            # Simulate Ctrl+C overwriting clipboard with text.
            fake.EmptyClipboard()
            fake.SetClipboardData(win32con.CF_UNICODETEXT, "selected text")

            files.restore_clipboard_snapshot(snapshot)

        self.assertEqual(fake.data.get(win32con.CF_DIB), b"DIB-IMAGE-BYTES")
        self.assertIn(win32con.CF_BITMAP, fake.data)
        self.assertNotIn(win32con.CF_UNICODETEXT, fake.data)

    def test_png_and_custom_formats_are_preserved(self):
        fake = FakeWin32Clipboard(initial_data={0xC002: b"\x89PNG-DATA", win32con.CF_UNICODETEXT: "caption"})
        with mock.patch.object(files, "win32clipboard", fake):
            snapshot = files.capture_clipboard_snapshot()
            self.assertTrue(snapshot["complete"])
            fake.EmptyClipboard()
            files.restore_clipboard_snapshot(snapshot)

        self.assertEqual(fake.data.get(0xC002), b"\x89PNG-DATA")
        self.assertEqual(fake.data.get(win32con.CF_UNICODETEXT), "caption")

    def test_unrestorable_bitmap_without_dib_is_marked_incomplete_and_never_emptied(self):
        fake = FakeWin32Clipboard(initial_data={win32con.CF_BITMAP: 12345}, synthesized_dib=None)
        with mock.patch.object(files, "win32clipboard", fake):
            snapshot = files.capture_clipboard_snapshot()
            self.assertFalse(snapshot["complete"])
            files.restore_clipboard_snapshot(snapshot)

        # Clipboard was NOT cleared because snapshot was incomplete with no serializable data.
        self.assertEqual(fake.data.get(win32con.CF_BITMAP), 12345)


class ClipboardWin32SafetyTests(unittest.TestCase):
    def test_win32_input_struct_size_matches_platform(self):
        expected = 40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28
        self.assertEqual(ctypes.sizeof(clipboard._INPUT), expected)

    def test_terminal_window_detection(self):
        with mock.patch.object(clipboard.win32gui, "GetClassName", return_value="CASCADIA_HOSTING_WINDOW_CLASS"):
            self.assertTrue(clipboard._is_terminal_window(123))
        with mock.patch.object(clipboard.win32gui, "GetClassName", return_value="ConsoleWindowClass"):
            self.assertTrue(clipboard._is_terminal_window(123))
        with mock.patch.object(clipboard.win32gui, "GetClassName", return_value="Chrome_WidgetWin_1"):
            self.assertFalse(clipboard._is_terminal_window(123))


class AudioGenAndAlignmentTests(unittest.IsolatedAsyncioTestCase):
    def test_load_timestamps_ignores_wav_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            wav_path = Path(tmp) / "sample.wav"
            wav_path.write_bytes(b"RIFF\x00\x00\x00\x00WAVEfmt ")
            self.assertIsNone(audio_gen.load_timestamps(str(wav_path)))

    async def test_cancelled_audio_generation_leaves_no_partial_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            output_path = Path(tmp) / "sample.mp3"
            output_path.write_bytes(b"existing-good-audio")

            class SlowComm:
                async def stream(self):
                    yield {"type": "audio", "data": b"partial"}
                    await asyncio.sleep(5)

            fake_edge = types.SimpleNamespace(Communicate=mock.Mock(return_value=SlowComm()))
            with mock.patch.object(audio_gen, "load_edge_tts", new=mock.AsyncMock(return_value=fake_edge)):
                task = asyncio.create_task(
                    audio_gen.generate_audio_with_timestamps_async("hi", "v", "+0%", "+0%", "+0Hz", str(output_path))
                )
                await asyncio.sleep(0.05)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task

            self.assertEqual(output_path.read_bytes(), b"existing-good-audio")
            self.assertEqual(list(Path(tmp).glob(".*.tmp")), [])

    def test_alignment_handles_unicode_case_expansion(self):
        result = AlignmentEngine().align(
            "İstanbul is great.",
            [
                {"text": "istanbul", "offset": 0, "duration": 5_000_000},
                {"text": "is", "offset": 5_000_000, "duration": 2_000_000},
                {"text": "great", "offset": 7_000_000, "duration": 4_000_000},
            ],
        )
        self.assertGreaterEqual(len(result["words"]), 3)
        self.assertEqual(result["words"][0]["text"], "İstanbul")


class I18nAndHtmlCleanupTests(unittest.TestCase):
    def test_required_user_error_keys_exist_and_fallback_works(self):
        translations = json.loads((APP_ROOT / "assets" / "translations.json").read_text(encoding="utf-8"))
        for lang in ("zh", "en"):
            for key in (
                "status_no_text_error",
                "status_no_voice_error",
                "status_timeout_error",
                "audio_device_unavailable",
                "history_delete_failed",
                "history_clear_failed",
            ):
                self.assertIn(key, translations[lang], f"Missing {key} in {lang}")

        mgr = I18nManager()
        self.assertEqual(mgr.get("nonexistent_key_for_test", "Fallback Text"), "Fallback Text")
        self.assertEqual(mgr.get("nonexistent_key_for_test"), "nonexistent_key_for_test")

    def test_home_view_clean_text_input_preserves_math_inequalities(self):
        from ui.home_view import HomeView

        dummy = HomeView.__new__(HomeView)
        dummy.text_input = types.SimpleNamespace(value="<b>Hello</b> a < b and c > d &amp; x")
        dummy._safe_update = lambda *args: None
        dummy.clean_text_input()
        self.assertEqual(dummy.text_input.value, "Hello a < b and c > d & x")


if __name__ == "__main__":
    unittest.main()
