from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


PROJECT_DIR = Path(__file__).resolve().parents[1] / "Anki-TTS-Flet"
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

# Isolate config.constants before importing the provider.
_IMPORT_DATA_ROOT = tempfile.TemporaryDirectory()
os.environ["APPDATA"] = _IMPORT_DATA_ROOT.name

from core.tts_local_kokoro_provider import LocalKokoroProvider  # noqa: E402
from core.tts_manager import TTSManager  # noqa: E402
from core.tts_types import SynthesisRequest, SynthesisResult  # noqa: E402


class KokoroCacheIdentityTests(unittest.TestCase):
    def test_rate_volume_and_pitch_are_part_of_cache_identity(self):
        provider = LocalKokoroProvider.__new__(LocalKokoroProvider)
        base = SynthesisRequest(text="hello", voice="edge-fallback", speaker_id=1)
        rate = SynthesisRequest(text="hello", voice="edge-fallback", speaker_id=1, rate="+10%")
        volume = SynthesisRequest(text="hello", voice="edge-fallback", speaker_id=1, volume="-10%")
        pitch = SynthesisRequest(text="hello", voice="edge-fallback", speaker_id=1, pitch="+5Hz")

        paths = {
            provider._build_output_path(request, 1)
            for request in [base, rate, volume, pitch]
        }

        self.assertEqual(len(paths), 4)

    def test_leading_dash_text_is_protected_from_cli_option_parsing(self):
        self.assertEqual(LocalKokoroProvider._build_cli_text_arg("--output-filename=evil.wav"), " --output-filename=evil.wav")
        self.assertEqual(LocalKokoroProvider._build_cli_text_arg("-5 degrees"), " -5 degrees")
        self.assertEqual(LocalKokoroProvider._build_cli_text_arg("hello"), "hello")

    def test_whitespace_is_normalized_in_cache_key(self):
        provider = LocalKokoroProvider.__new__(LocalKokoroProvider)
        p1 = provider._build_output_path(SynthesisRequest(text="hello   world\n", voice="v", speaker_id=0), 0)
        p2 = provider._build_output_path(SynthesisRequest(text="hello world", voice="v", speaker_id=0), 0)
        self.assertEqual(p1, p2)


class TTSFallbackPolicyTests(unittest.IsolatedAsyncioTestCase):
    async def test_cancelled_or_timed_out_local_synthesis_does_not_fallback_to_edge(self):
        settings = mock.Mock()
        settings.get.side_effect = lambda key, default=None: {
            "tts_engine": "local_kokoro",
            "local_engine_auto_fallback": True,
        }.get(key, default)

        manager = TTSManager.__new__(TTSManager)
        manager._settings = settings
        manager._providers = {}

        edge = mock.Mock()
        edge.provider_id = "edge_online"
        edge.synthesize = mock.AsyncMock(return_value=SynthesisResult(ok=True, engine="edge_online", audio_path="x.mp3"))
        manager.register(edge)

        for failure in (
            SynthesisResult(ok=False, engine="local_kokoro", error="kokoro_cancelled", metadata={"cancelled": True}),
            SynthesisResult(ok=False, engine="local_kokoro", error="kokoro_timeout"),
            SynthesisResult(ok=False, engine="local_kokoro", error="kokoro_text_too_long"),
        ):
            edge.synthesize.reset_mock()
            local = mock.Mock()
            local.provider_id = "local_kokoro"
            local.synthesize = mock.AsyncMock(return_value=failure)
            manager.register(local)

            res = await manager.synthesize(SynthesisRequest(text="hello", voice="v", engine="local_kokoro"))
            self.assertFalse(res.ok)
            self.assertEqual(res.error, failure.error)
            edge.synthesize.assert_not_awaited()

    async def test_unavailable_local_engine_still_falls_back_to_edge(self):
        settings = mock.Mock()
        settings.get.side_effect = lambda key, default=None: {
            "tts_engine": "local_kokoro",
            "local_engine_auto_fallback": True,
        }.get(key, default)

        manager = TTSManager.__new__(TTSManager)
        manager._settings = settings
        manager._providers = {}

        edge = mock.Mock()
        edge.provider_id = "edge_online"
        edge.synthesize = mock.AsyncMock(return_value=SynthesisResult(ok=True, engine="edge_online", audio_path="x.mp3"))
        local = mock.Mock()
        local.provider_id = "local_kokoro"
        local.synthesize = mock.AsyncMock(return_value=SynthesisResult(ok=False, engine="local_kokoro", error="missing_runtime"))
        manager.register(edge)
        manager.register(local)

        res = await manager.synthesize(SynthesisRequest(text="hello", voice="v", engine="local_kokoro"))
        self.assertTrue(res.ok)
        self.assertEqual(res.metadata.get("fallback_from"), "local_kokoro")
        edge.synthesize.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
