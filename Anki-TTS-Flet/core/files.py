import os
import ctypes
from ctypes import wintypes
import time
import struct
import win32clipboard
import win32con
import pygame
from config.constants import AUDIO_DIR, DEFAULT_MAX_AUDIO_FILES
from utils.i18n import i18n


def _build_dropfiles_payload(paths):
    file_block = ("\0".join(paths) + "\0\0").encode("utf-16le")
    header = struct.pack("<IiiII", 20, 0, 0, 0, 1)
    return header + file_block


def _set_clipboard_data(fmt, data):
    if fmt == win32con.CF_HDROP:
        if isinstance(data, (list, tuple)):
            payload = _build_dropfiles_payload([os.path.abspath(path) for path in data])
        else:
            payload = data
        win32clipboard.SetClipboardData(win32con.CF_HDROP, payload)
        return
    win32clipboard.SetClipboardData(fmt, data)

_GDI_OR_NON_SERIALIZABLE_FORMATS = {
    getattr(win32con, "CF_BITMAP", 2),
    getattr(win32con, "CF_METAFILEPICT", 3),
    getattr(win32con, "CF_PALETTE", 9),
    getattr(win32con, "CF_ENHMETAFILE", 14),
    getattr(win32con, "CF_OWNERDISPLAY", 0x0080),
    getattr(win32con, "CF_DSPTEXT", 0x0081),
    getattr(win32con, "CF_DSPBITMAP", 0x0082),
    getattr(win32con, "CF_DSPMETAFILEPICT", 0x0083),
    getattr(win32con, "CF_DSPENHMETAFILE", 0x008E),
}

_VOLATILE_OLE_FORMAT_NAMES = {
    "DataObject",
    "Ole Private Data",
    "Object Descriptor",
    "Link Source",
    "Link Source Descriptor",
    "Embed Source",
    "Embedded Object",
}

_SUBSTITUTABLE_FORMATS = {
    # Windows auto-synthesizes legacy/locale text formats when CF_UNICODETEXT is restored.
    win32con.CF_TEXT: (win32con.CF_UNICODETEXT,),
    win32con.CF_OEMTEXT: (win32con.CF_UNICODETEXT,),
    getattr(win32con, "CF_LOCALE", 16): (
        win32con.CF_UNICODETEXT,
        win32con.CF_TEXT,
        win32con.CF_OEMTEXT,
    ),
    # Windows auto-synthesizes CF_BITMAP / CF_DIB when DIBV5/DIB is restored.
    getattr(win32con, "CF_BITMAP", 2): (
        getattr(win32con, "CF_DIBV5", 17),
        getattr(win32con, "CF_DIB", 8),
    ),
    getattr(win32con, "CF_PALETTE", 9): (
        getattr(win32con, "CF_DIBV5", 17),
        getattr(win32con, "CF_DIB", 8),
    ),
    getattr(win32con, "CF_DIB", 8): (getattr(win32con, "CF_DIBV5", 17),),
}


def _is_non_serializable_format(fmt):
    if fmt in _GDI_OR_NON_SERIALIZABLE_FORMATS:
        return True
    if 0x0200 <= fmt <= 0x03FF:
        return True
    if fmt >= 0xC000:
        try:
            name = win32clipboard.GetClipboardFormatName(fmt)
            if name in _VOLATILE_OLE_FORMAT_NAMES:
                return True
        except Exception:
            pass
    return False


def _enumerate_clipboard_formats():
    formats = []
    if hasattr(win32clipboard, "EnumClipboardFormats"):
        fmt = 0
        seen = set()
        while True:
            fmt = win32clipboard.EnumClipboardFormats(fmt)
            if not fmt or fmt in seen:
                break
            seen.add(fmt)
            formats.append(fmt)
        return formats

    # Fallback for simplified mock backends without EnumClipboardFormats.
    candidates = [
        win32con.CF_UNICODETEXT,
        win32con.CF_TEXT,
        win32con.CF_HDROP,
        getattr(win32con, "CF_DIBV5", 17),
        getattr(win32con, "CF_DIB", 8),
        getattr(win32con, "CF_BITMAP", 2),
    ]
    for name in ("HTML Format", "PNG", "Rich Text Format"):
        try:
            reg = win32clipboard.RegisterClipboardFormat(name)
            if reg:
                candidates.append(reg)
        except Exception:
            pass
    return [fmt for fmt in candidates if win32clipboard.IsClipboardFormatAvailable(fmt)]


def _read_serializable_format(fmt):
    if fmt == win32con.CF_HDROP:
        data = win32clipboard.GetClipboardData(win32con.CF_HDROP)
        return tuple(data) if data else ()
    data = win32clipboard.GetClipboardData(fmt)
    if isinstance(data, bytearray):
        return bytes(data)
    if isinstance(data, (bytes, str)):
        return data
    return None


def capture_clipboard_snapshot():
    """Capture all restorable clipboard formats, including images (DIB/DIBV5/PNG).

    A snapshot is marked complete only when every enumerated format was either
    captured or is losslessly substituted by another format that was captured.
    """
    snapshot = {"formats": [], "complete": True, "unrestorable_formats": []}
    cf_bitmap = getattr(win32con, "CF_BITMAP", 2)
    cf_dib = getattr(win32con, "CF_DIB", 8)
    cf_dibv5 = getattr(win32con, "CF_DIBV5", 17)

    _open_clipboard_with_retry()
    try:
        available_formats = _enumerate_clipboard_formats()
        captured_formats = set()
        uncaptured_formats = []
        has_bitmap = cf_bitmap in available_formats or win32clipboard.IsClipboardFormatAvailable(cf_bitmap)

        for fmt in available_formats:
            if _is_non_serializable_format(fmt):
                uncaptured_formats.append(fmt)
                continue
            try:
                data = _read_serializable_format(fmt)
            except Exception:
                data = None
            if data is not None:
                snapshot["formats"].append((fmt, data))
                captured_formats.add(fmt)
            else:
                uncaptured_formats.append(fmt)

        # If clipboard has a GDI bitmap (e.g. screenshot), ensure DIB bytes are captured
        # so Windows re-synthesizes CF_BITMAP on restore.
        if has_bitmap and cf_dib not in captured_formats and cf_dibv5 not in captured_formats:
            for dib_fmt in (cf_dibv5, cf_dib):
                if win32clipboard.IsClipboardFormatAvailable(dib_fmt):
                    try:
                        data = _read_serializable_format(dib_fmt)
                    except Exception:
                        data = None
                    if data is not None:
                        snapshot["formats"].append((dib_fmt, data))
                        captured_formats.add(dib_fmt)
            if cf_dib not in captured_formats and cf_dibv5 not in captured_formats and cf_bitmap not in uncaptured_formats:
                uncaptured_formats.append(cf_bitmap)

        for fmt in uncaptured_formats:
            if fmt in captured_formats:
                continue
            substitutes = _SUBSTITUTABLE_FORMATS.get(fmt, ())
            if any(sub in captured_formats for sub in substitutes):
                continue
            if fmt not in snapshot["unrestorable_formats"]:
                snapshot["unrestorable_formats"].append(fmt)

        if snapshot["unrestorable_formats"]:
            snapshot["complete"] = False
    finally:
        win32clipboard.CloseClipboard()
    return snapshot


def restore_clipboard_snapshot(snapshot):
    if snapshot is None or not snapshot.get("complete", True):
        return
    formats = snapshot.get("formats", [])
    _open_clipboard_with_retry()
    try:
        win32clipboard.EmptyClipboard()
        for fmt, data in formats:
            try:
                _set_clipboard_data(fmt, data)
            except Exception:
                continue
    finally:
        win32clipboard.CloseClipboard()


def copy_file_to_clipboard(file_path):
    """
    Copies a file to the clipboard using CF_HDROP.
    Returns True if successful, raises Exception otherwise.
    """
    try:
        abs_path = os.path.abspath(file_path)
        for _ in range(3):
            _open_clipboard_with_retry()
            try:
                win32clipboard.EmptyClipboard()
                _set_clipboard_data(win32con.CF_HDROP, (abs_path,))
                preferred_drop_effect = win32clipboard.RegisterClipboardFormat("Preferred DropEffect")
                win32clipboard.SetClipboardData(preferred_drop_effect, struct.pack("<I", 1))
            finally:
                win32clipboard.CloseClipboard()

            clipboard_files = get_clipboard_file_list()
            normalized_files = {os.path.abspath(path) for path in clipboard_files}
            if abs_path in normalized_files:
                print(i18n.get("debug_file_copied", file_path))
                return True
            time.sleep(0.05)

        raise RuntimeError(f"File clipboard verification failed: {abs_path}")
    except Exception as e:
        print(i18n.get("debug_copy_fail", e))
        raise e


def get_clipboard_file_list():
    opened = False
    _open_clipboard_with_retry()
    opened = True
    try:
        if not win32clipboard.IsClipboardFormatAvailable(win32con.CF_HDROP):
            return []
        data = win32clipboard.GetClipboardData(win32con.CF_HDROP)
        return list(data) if data else []
    finally:
        if opened:
            try:
                win32clipboard.CloseClipboard()
            except Exception:
                pass


def _open_clipboard_with_retry(retries=12, delay=0.03):
    last_error = None
    for _ in range(retries):
        try:
            win32clipboard.OpenClipboard()
            return
        except Exception as ex:
            last_error = ex
            time.sleep(delay)
    raise last_error

def manage_audio_files(max_files=DEFAULT_MAX_AUDIO_FILES):
    """
    Manages audio files in the audio directory, keeping only the most recent ones.
    """
    try:
        max_f = int(max_files)
        max_f = max(1, min(50, max_f))
    except (ValueError, TypeError):
        max_f = DEFAULT_MAX_AUDIO_FILES

    try:
        if not os.path.exists(AUDIO_DIR):
            return

        files = sorted(
            [f for f in os.listdir(AUDIO_DIR) if f.endswith(".mp3")],
            key=lambda x: os.path.getctime(os.path.join(AUDIO_DIR, x))
        )
        
        while len(files) > max_f:
            file_rm = files.pop(0)
            path_rm = os.path.join(AUDIO_DIR, file_rm)
            try:
                mixer_busy = False
                if pygame.mixer.get_init():
                    mixer_busy = pygame.mixer.music.get_busy()
                
                if mixer_busy:
                    print(i18n.get("debug_delete_busy", file_rm))
                    
                os.remove(path_rm)
                print(i18n.get("debug_delete_file", file_rm))
            except PermissionError as e:
                print(i18n.get("debug_delete_fail_permission", file_rm, e))
            except OSError as e:
                print(i18n.get("debug_delete_fail_os", file_rm, e))
                
    except Exception as e:
        print(i18n.get("debug_manage_files_error", e))
