import os
import re
import asyncio
import json
import hashlib
import tempfile
from core.edge_runtime import load_edge_tts
from config.constants import AUDIO_DIR
from utils.text import sanitize_text
from utils.i18n import i18n

from core.alignment import AlignmentEngine


def _timestamps_path_for(audio_path: str) -> str | None:
    """Return the companion timestamps path for an MP3 audio file, or None for other formats."""
    if not audio_path:
        return None
    base, ext = os.path.splitext(audio_path)
    if ext.lower() != ".mp3" or not base:
        return None
    return f"{base}.timestamps.json"


def _has_cjk(text: str) -> bool:
    for ch in text or "":
        if "\u4e00" <= ch <= "\u9fff":
            return True
    return False


def _extract_voice_locale(voice: str) -> str | None:
    """Best-effort locale extraction for Edge voice name/shortname."""
    raw = (voice or "").strip()
    if not raw:
        return None

    # Full name: Microsoft Server Speech Text to Speech Voice (zh-CN, XiaoxiaoNeural)
    m = re.search(r"Voice\s*\(\s*([a-z]{2,3}-[A-Z]{2,}(?:-[A-Za-z]+)?)\s*,", raw)
    if m:
        return m.group(1)

    # Short name: zh-CN-XiaoxiaoNeural
    m = re.match(r"^([a-z]{2,3}-[A-Z]{2,}(?:-[A-Za-z]+)?)-", raw)
    if m:
        return m.group(1)

    return None

async def generate_audio_with_timestamps_async(text, voice, rate, volume, pitch, output_path):
    """
    Async function to generate audio using edge_tts and capture word boundaries.
    Writes atomically via temporary files and cleans up on errors or cancellation.
    """
    tmp_audio_path = None
    tmp_timestamps_path = None
    timestamps_path = _timestamps_path_for(output_path)

    def _cleanup_temp_files():
        for temp_path in (tmp_audio_path, tmp_timestamps_path):
            if temp_path:
                try:
                    if os.path.exists(temp_path):
                        os.remove(temp_path)
                except OSError:
                    pass

    try:
        edge_tts = await load_edge_tts()
        # boundary='WordBoundary' required since edge-tts 7.x changed default to SentenceBoundary
        comm = edge_tts.Communicate(text, voice, rate=rate, volume=volume, pitch=pitch, boundary="WordBoundary")

        word_boundaries = []
        audio_chunks = []

        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                audio_chunks.append(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                word_boundaries.append({
                    "text": chunk["text"],
                    "offset": chunk["offset"],
                    "duration": chunk["duration"]
                })

        if not audio_chunks:
            raise RuntimeError("No audio was received")

        # Use AlignmentEngine to generate precise mappings
        engine = AlignmentEngine()
        alignment_data = engine.align(text, word_boundaries)

        # Create timestamps data
        timestamps_data = {
            "text": text,
            "sentences": alignment_data["sentences"],
            "words": alignment_data["words"]
        }

        output_dir = os.path.dirname(os.path.abspath(output_path))
        os.makedirs(output_dir, exist_ok=True)

        # Write audio atomically via temporary file
        audio_fd, tmp_audio_path = tempfile.mkstemp(prefix=".audio-", suffix=".tmp", dir=output_dir)
        with os.fdopen(audio_fd, "wb") as f:
            for chunk in audio_chunks:
                f.write(chunk)
            f.flush()
            os.fsync(f.fileno())

        # Write timestamps atomically via temporary file
        if timestamps_path:
            ts_fd, tmp_timestamps_path = tempfile.mkstemp(prefix=".timestamps-", suffix=".tmp", dir=output_dir)
            with os.fdopen(ts_fd, "w", encoding="utf-8") as f:
                json.dump(timestamps_data, f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())

        os.replace(tmp_audio_path, output_path)
        tmp_audio_path = None
        if timestamps_path and tmp_timestamps_path:
            os.replace(tmp_timestamps_path, timestamps_path)
            tmp_timestamps_path = None

        print(i18n.get("debug_edge_tts_ok", output_path))
        if timestamps_path:
            print(f"DEBUG: Timestamps saved to {timestamps_path}")

        return output_path, timestamps_data

    except asyncio.CancelledError:
        _cleanup_temp_files()
        raise
    except Exception as e:
        _cleanup_temp_files()
        original_msg = str(e)
        msg = original_msg

        if "No audio was received" in original_msg:
            locale = (_extract_voice_locale(voice) or "").strip()
            locale_l = locale.lower()
            text_has_cjk = _has_cjk(text)

            # Most common case: Chinese text + non-zh voice -> Edge returns NoAudioReceived.
            if text_has_cjk and locale and not locale_l.startswith("zh"):
                msg = i18n.get(
                    "status_edge_locale_mismatch",
                    locale=locale,
                )
            else:
                msg = i18n.get("status_edge_no_audio_received", original_msg)
        print(i18n.get("debug_edge_tts_fail", msg))
        # Let caller surface the actual error instead of a generic "internal error".
        raise RuntimeError(msg) from e


async def generate_audio_task(text, voice, rate, volume, pitch):
    """
    Pure async wrapper for Flet usage.
    Returns (path, error, timestamps_data).
    """
    text = sanitize_text(text)
    if not text:
        return None, i18n.get("debug_empty_text"), None

    cache_payload = json.dumps(
        {
            "text": text,
            "voice": voice,
            "rate": rate,
            "volume": volume,
            "pitch": pitch,
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    cache_key = hashlib.sha1(cache_payload.encode("utf-8")).hexdigest()
    match = re.search(r", (.*Neural)\)$", voice)
    part = re.sub(r'\W+', '', match.group(1)) if match else "Unknown"
    fname = f"Anki-TTS-Edge_{part}_{cache_key[:16]}.mp3"
    out_path = os.path.join(AUDIO_DIR, fname)

    if os.path.exists(out_path):
        cached_timestamps = load_timestamps(out_path)
        if cached_timestamps:
            print(f"DEBUG: Audio cache hit -> {out_path}")
            return out_path, None, cached_timestamps
    
    print(i18n.get("debug_generating_audio", voice, rate, volume, pitch))
    print(i18n.get("debug_output_path", out_path))

    try:
        result, timestamps = await generate_audio_with_timestamps_async(
            text, voice, rate, volume, pitch, out_path
        )
        if result:
            return result, None, timestamps
        else:
            return None, i18n.get("debug_edge_tts_internal_error"), None
    except Exception as e:
        return None, str(e), None


def load_timestamps(audio_path):
    """
    Load timestamps data from JSON file associated with an audio file.
    Returns timestamps_data dict or None if not found.
    """
    timestamps_path = _timestamps_path_for(audio_path)
    if timestamps_path and os.path.exists(timestamps_path):
        try:
            with open(timestamps_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            print(f"DEBUG: Failed to load timestamps: {e}")
    return None
