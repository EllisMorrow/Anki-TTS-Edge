import flet as ft
from utils.i18n import i18n
import threading
import ctypes
import asyncio
import inspect
import re
import time
from config.constants import CUSTOM_WINDOW_TITLE, ICON_PATH, APP_VERSION, DEFAULT_VOICE
from ui.home_view import HomeView, MAX_HIGHLIGHT_WORDS
from core.voices import get_cached_voices, fetch_voices_from_network
from core.edge_runtime import load_edge_tts
from core.kokoro_voice_catalog import build_kokoro_v1_1_voice_catalog
from ui.history_view import HistoryView
from ui.settings_view import SettingsView
from core.audio_gen import load_timestamps
from core.history import history_manager
from config.settings import settings_manager
from config.ui_scale import UiScale, normalize_ui_scale_percent
from core.tts_manager import TTSManager
from core.tts_types import SynthesisRequest
from utils.text import sanitize_text
from datetime import datetime
import os
import pygame
from core.files import copy_file_to_clipboard
from core.clipboard import MonitorManager
from core.tray import TrayIconManager
from core.local_engine_manager import LocalEngineManager
import logging
import multiprocessing

# Load saved language setting before UI initialization
saved_language = settings_manager.get("language", "zh")
i18n.set_language(saved_language)

async def main(page: ft.Page):
    async def maybe_await(result):
        if inspect.isawaitable(result):
            await result

    # 1. Page Configuration
    page.title = f"{CUSTOM_WINDOW_TITLE} v{APP_VERSION}"

    ui_scale = UiScale(settings_manager.get("ui_scale_percent", 100))
    px = ui_scale.px
    font = ui_scale.font
    
    # Load Window Dimensions (Default: 750x850)
    saved_width = settings_manager.get("window_width", 750)
    saved_height = settings_manager.get("window_height", 850)
    
    # Ensure integer conversion (settings might store as string)
    try:
        saved_width = int(saved_width) if saved_width else 750
        saved_height = int(saved_height) if saved_height else 850
    except (ValueError, TypeError):
        saved_width, saved_height = 750, 850
    
    print(f"DEBUG: Loading window size: {saved_width}x{saved_height}")
    
    # Set window size BEFORE showing (prevents flash)
    page.window.width = saved_width
    page.window.height = saved_height
    page.window.min_width = 400
    page.window.min_height = 500
    page.padding = 0
    page.spacing = 0
    
    # Set window icon (same as tray icon)
    page.window.icon = ICON_PATH
    
    # Center window on screen
    await maybe_await(page.window.center())
    
    # Note: handle_resize will be defined and bound later after settings_view is created
    
    # Theme — keep custom palette, but tolerate older Flet ColorScheme fields in packaged builds.
    def create_compatible_color_scheme(**kwargs):
        filtered_kwargs = dict(kwargs)
        while True:
            try:
                return ft.ColorScheme(**filtered_kwargs)
            except TypeError as exc:
                match = re.search(r"unexpected keyword argument '([^']+)'", str(exc))
                if not match:
                    raise
                unsupported_key = match.group(1)
                if unsupported_key not in filtered_kwargs:
                    raise
                filtered_kwargs.pop(unsupported_key)

    def create_scaled_text_theme(text_color):
        return ft.TextTheme(
            body_large=ft.TextStyle(size=font(16), color=text_color),
            body_medium=ft.TextStyle(size=font(14), color=text_color),
            body_small=ft.TextStyle(size=font(12), color=text_color),
            display_large=ft.TextStyle(size=font(57), color=text_color),
            display_medium=ft.TextStyle(size=font(45), color=text_color),
            display_small=ft.TextStyle(size=font(36), color=text_color),
            headline_large=ft.TextStyle(size=font(32), color=text_color),
            headline_medium=ft.TextStyle(size=font(28), color=text_color),
            headline_small=ft.TextStyle(size=font(24), color=text_color),
            label_large=ft.TextStyle(size=font(14), color=text_color),
            label_medium=ft.TextStyle(size=font(12), color=text_color),
            label_small=ft.TextStyle(size=font(11), color=text_color),
            title_large=ft.TextStyle(size=font(22), color=text_color),
            title_medium=ft.TextStyle(size=font(16), color=text_color),
            title_small=ft.TextStyle(size=font(14), color=text_color),
        )

    visual_density = (
        ft.VisualDensity.COMPACT
        if ui_scale.percent <= 90
        else ft.VisualDensity.COMFORTABLE
        if ui_scale.percent >= 110
        else ft.VisualDensity.STANDARD
    )

    def scaled_control_themes(text_color):
        # Keep the native Material geometry exactly as before at 100%.
        if ui_scale.percent == 100:
            return {}

        button_size = ft.Size(px(64), px(40))
        button_padding = ft.padding.symmetric(horizontal=px(24), vertical=px(8))
        button_geometry = dict(
            minimum_size=button_size,
            padding=button_padding,
            visual_density=ft.VisualDensity.STANDARD,
        )
        return dict(
            elevated_button_theme=ft.ElevatedButtonTheme(**button_geometry),
            outlined_button_theme=ft.OutlinedButtonTheme(**button_geometry),
            filled_button_theme=ft.FilledButtonTheme(**button_geometry),
            text_button_theme=ft.TextButtonTheme(
                minimum_size=button_size,
                padding=ft.padding.symmetric(horizontal=px(12), vertical=px(8)),
                visual_density=ft.VisualDensity.STANDARD,
            ),
            icon_button_theme=ft.IconButtonTheme(
                icon_size=px(24),
                fixed_size=ft.Size(px(48), px(48)),
                padding=px(8),
                visual_density=ft.VisualDensity.STANDARD,
            ),
            slider_theme=ft.SliderTheme(
                track_height=px(4),
                thumb_size=ft.Size(px(20), px(20)),
                padding=ft.padding.symmetric(horizontal=px(24), vertical=px(14)),
                value_indicator_text_style=ft.TextStyle(size=font(14)),
                year_2023=False,
            ),
            tooltip_theme=ft.TooltipTheme(
                text_style=ft.TextStyle(size=font(12)),
                padding=ft.padding.symmetric(horizontal=px(10), vertical=px(6)),
                vertical_offset=px(16),
            ),
            dialog_theme=ft.DialogTheme(
                title_text_style=ft.TextStyle(size=font(20), color=text_color),
                content_text_style=ft.TextStyle(size=font(14), color=text_color),
                actions_padding=px(8),
            ),
            snackbar_theme=ft.SnackBarTheme(
                content_text_style=ft.TextStyle(size=font(14), color=ft.Colors.WHITE),
            ),
            scrollbar_theme=ft.ScrollbarTheme(
                thickness=px(8, minimum=3),
                radius=px(4),
            ),
        )

    page.theme = ft.Theme(
        color_scheme_seed="#475569",
        text_theme=create_scaled_text_theme("#1E293B"),
        icon_theme=ft.IconTheme(size=px(24)),
        visual_density=visual_density,
        **scaled_control_themes("#1E293B"),
        color_scheme=create_compatible_color_scheme(
            primary="#475569",                   # Slate-600: neutral, professional
            on_primary="#FFFFFF",
            primary_container="#E2E8F0",         # Slate-200: soft container
            on_primary_container="#1E293B",       # Slate-800: readable text
            secondary="#64748B",                  # Slate-500: muted accent
            secondary_container="#F1F5F9",        # Slate-100
            surface="#FAFAFA",                    # Neutral white
            on_surface="#1E293B",                 # Slate-800
            surface_variant="#F1F5F9",            # Slate-100
            outline="#94A3B8",                    # Slate-400
        ),
    )
    page.dark_theme = ft.Theme(
        color_scheme_seed="#94A3B8",
        text_theme=create_scaled_text_theme("#E2E8F0"),
        icon_theme=ft.IconTheme(size=px(24)),
        visual_density=visual_density,
        **scaled_control_themes("#E2E8F0"),
        color_scheme=create_compatible_color_scheme(
            primary="#94A3B8",                    # Slate-400
            on_primary="#0F172A",                 # Slate-900
            primary_container="#334155",           # Slate-700
            on_primary_container="#CBD5E1",        # Slate-300
            secondary="#64748B",                   # Slate-500
            secondary_container="#1E293B",         # Slate-800
            surface="#1E293B",                     # Slate-800
            on_surface="#E2E8F0",                  # Slate-200
            surface_variant="#334155",             # Slate-700
            outline="#64748B",                     # Slate-500
            background="#0F172A",                  # Slate-900
        ),
    )
    page.theme_mode = (
        ft.ThemeMode.DARK
        if settings_manager.get("appearance_mode", "light") == "dark"
        else ft.ThemeMode.LIGHT
    )
    
    
    # Helper for Snackbar (Flet 0.28+ uses page.open instead of removed page.snack_bar)
    def show_message(msg, is_error=False, bgcolor=None):
        color = bgcolor or (ft.Colors.RED_700 if is_error else ft.Colors.GREEN_700)
        snack = ft.SnackBar(
            content=ft.Text(str(msg), size=font(14), color=ft.Colors.WHITE),
            bgcolor=color,
        )
        if hasattr(page, "open"):
            page.open(snack)
        else:
            page.overlay.append(snack)
            snack.open = True
            page.update()

    # Helper functions removed


    # 2. Top Navigation
    # Create views first so we can switch them in place.
    home_view = HomeView(page, ui_scale)
    home_view.set_favorites(settings_manager.get_voice_favorites())
    home_view.set_language_filters(
        settings_manager.get("language_filter_left"),
        settings_manager.get("language_filter_right"),
    )
    home_view.set_params(
        settings_manager.get("rate", 0),
        settings_manager.get("volume", 0),
    )

    def handle_language_filter_changed(side: str, lang_value: str):
        key = "language_filter_left" if side == "left" else "language_filter_right"
        if settings_manager.get(key) == lang_value:
            return
        settings_manager.set(key, lang_value)
        settings_manager.save_settings()

    def handle_params_changed(rate_val: int, volume_val: int):
        changed = False
        if settings_manager.get("rate", 0) != rate_val:
            settings_manager.set("rate", rate_val)
            changed = True
        if settings_manager.get("volume", 0) != volume_val:
            settings_manager.set("volume", volume_val)
            changed = True
        if changed:
            settings_manager.save_settings()

    home_view.on_language_filter_changed = handle_language_filter_changed
    home_view.on_params_changed = handle_params_changed

    def handle_favorite_toggled(key: str, is_favorite: bool):
        if not settings_manager.set_voice_favorite_key(key, is_favorite):
            home_view.set_favorites(settings_manager.get_voice_favorites())
            show_message(i18n.get("voice_favorite_save_failed"), True)

    home_view.on_favorite_toggled = handle_favorite_toggled
    history_view = HistoryView(page, ui_scale)
    settings_view = SettingsView(page, ui_scale)
    home_view.set_compact_height_layout(saved_height / ui_scale.factor < 700)
    local_engine_manager = LocalEngineManager(settings_manager)
    
    nav_state = {"index": 0}
    nav_items = []
    tab_specs = [
        {
            "label_key": "tab_voices",
            "fallback": "合成",
            "icon": ft.Icons.RECORD_VOICE_OVER,
            "view": home_view,
        },
        {
            "label_key": "history_panel_title",
            "fallback": "历史",
            "icon": ft.Icons.HISTORY,
            "view": history_view,
        },
        {
            "label_key": "tab_settings",
            "fallback": "设置",
            "icon": ft.Icons.SETTINGS,
            "view": settings_view,
        },
    ]

    def refresh_navigation_styles():
        is_dark = page.theme_mode == ft.ThemeMode.DARK
        active_text = "#E2E8F0" if is_dark else "#1E293B"
        inactive_text = "#94A3B8" if is_dark else "#64748B"
        active_bg = "#334155" if is_dark else "#E2E8F0"

        for index, spec in enumerate(tab_specs):
            is_active = nav_state["index"] == index
            spec["icon_control"].color = active_text if is_active else inactive_text
            spec["label_control"].color = active_text if is_active else inactive_text
            spec["label_control"].weight = "w700" if is_active else "w600"
            spec["nav_item"].bgcolor = active_bg if is_active else None

    def set_active_view(index, should_update=True):
        nav_state["index"] = index
        view_host.content = tab_specs[index]["view"]
        refresh_navigation_styles()
        if should_update:
            navigation_bar.update()
            view_host.update()
            if index == 0:
                home_view.focus_selected_voices()

    for index, spec in enumerate(tab_specs):
        spec["icon_control"] = ft.Icon(spec["icon"], size=px(18))
        spec["label_control"] = ft.Text(
            i18n.get(spec["label_key"], spec["fallback"]),
            size=font(11),
            weight="w600",
        )
        spec["nav_item"] = ft.Container(
            content=ft.Row(
                [
                    spec["icon_control"],
                    spec["label_control"],
                ],
                spacing=px(4),
                alignment=ft.MainAxisAlignment.CENTER,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=ft.padding.symmetric(vertical=px(4), horizontal=px(10)),
            border_radius=px(6),
            ink=True,
            on_click=lambda e, idx=index: set_active_view(idx),
        )
        nav_items.append(spec["nav_item"])

    view_host = ft.Container(content=home_view, expand=True)
    navigation_bar = ft.Container(
        content=ft.Row(nav_items, spacing=px(8), alignment=ft.MainAxisAlignment.START),
        padding=ft.padding.symmetric(horizontal=px(12), vertical=px(6)),
    )
    main_layout = ft.Column(
        [
            navigation_bar,
            ft.Divider(height=px(1, minimum=1), thickness=px(1, minimum=1)),
            view_host,
        ],
        expand=True,
        spacing=0,
    )
    refresh_navigation_styles()

    # Language change handler - refresh UI text
    def handle_language_change(new_lang):
        """Refresh UI elements when language changes"""
        nonlocal kokoro_voice_catalog
        print(f"DEBUG: Language changed to {new_lang}, refreshing UI...")
        
        for spec in tab_specs:
            spec["label_control"].value = i18n.get(spec["label_key"], spec["fallback"])
        
        # Update page title
        page.title = f"{CUSTOM_WINDOW_TITLE} v{APP_VERSION}"
        home_view.refresh_texts()
        history_view.refresh_texts()
        settings_view.refresh_texts()
        refresh_local_engine_status_ui()

        # Rebuild offline catalog labels and refresh voice list if currently in offline mode.
        kokoro_voice_catalog = build_kokoro_v1_1_voice_catalog(i18n.current_language)
        if (settings_manager.get("tts_engine", "edge_online") or "edge_online") == "local_kokoro":
            home_view.populate_voices(kokoro_voice_catalog)
            home_view.set_local_voice_sids(get_local_sid_for_slot("left"), get_local_sid_for_slot("right"))

        refresh_navigation_styles()
        navigation_bar.update()
        view_host.update()
    
    settings_view.on_language_changed = handle_language_change
    monitor_manager = None
    tray_manager = None

    def refresh_local_engine_status_ui():
        try:
            settings_view.update_local_engine_status(settings_manager.settings, base_dir=str(local_engine_manager.base_dir))
        except Exception as ex:
            print(f"DEBUG: local engine status ui refresh failed: {ex}")

    def handle_local_engine_open_dir():
        try:
            if os.name == "nt":
                os.startfile(str(local_engine_manager.base_dir))
        except Exception as ex:
            show_message(f"Open engine dir failed: {ex}", True)

    def handle_local_engine_manual_instructions():
        return local_engine_manager.build_manual_download_instructions()

    def handle_local_engine_install_clicked():
        async def _task():
            settings_view.set_local_engine_busy(True, i18n.get("local_engine_busy_installing"))
            try:
                result = await asyncio.to_thread(local_engine_manager.install_default)
            except Exception as ex:
                result = {"ok": False, "error": str(ex)}
            finally:
                settings_view.set_local_engine_busy(False)
                refresh_local_engine_status_ui()

            if result.get("ok"):
                health = result.get("healthcheck") if isinstance(result, dict) else None
                if isinstance(health, dict) and health.get("ok"):
                    show_message(i18n.get("local_engine_install_ok"))
                else:
                    err = (health or {}).get("error") if isinstance(health, dict) else "unknown"
                    show_message(i18n.get("local_engine_install_check_failed", error=err), True)
            else:
                show_message(i18n.get("local_engine_install_failed", error=result.get("error")), True)

        page.run_task(_task)

    def handle_local_engine_healthcheck_clicked():
        async def _task():
            settings_view.set_local_engine_busy(True, i18n.get("local_engine_busy_checking"))
            try:
                result = await asyncio.to_thread(local_engine_manager.healthcheck)
            except Exception as ex:
                result = {"ok": False, "error": str(ex)}
            finally:
                settings_view.set_local_engine_busy(False)
                refresh_local_engine_status_ui()

            if result.get("ok"):
                show_message(i18n.get("local_engine_healthcheck_ok"))
            else:
                show_message(i18n.get("local_engine_healthcheck_failed", error=result.get("error")), True)

        page.run_task(_task)

    def handle_local_engine_uninstall_clicked():
        async def _task():
            settings_view.set_local_engine_busy(True, i18n.get("local_engine_busy_uninstalling"))
            try:
                result = await asyncio.to_thread(local_engine_manager.uninstall)
            except Exception as ex:
                result = {"ok": False, "error": str(ex)}
            finally:
                settings_view.set_local_engine_busy(False)
                refresh_local_engine_status_ui()

            if result.get("ok"):
                show_message(i18n.get("local_engine_uninstall_ok"))
            else:
                show_message(i18n.get("local_engine_uninstall_failed", error=result.get("error")), True)

        page.run_task(_task)

    settings_view.on_local_engine_install = handle_local_engine_install_clicked
    settings_view.on_local_engine_healthcheck = handle_local_engine_healthcheck_clicked
    settings_view.on_local_engine_uninstall = handle_local_engine_uninstall_clicked
    settings_view.on_local_engine_manual_instructions = handle_local_engine_manual_instructions
    settings_view.on_local_engine_open_dir = handle_local_engine_open_dir

    async def restore_main_window():
        page.window.minimized = False
        page.window.visible = True
        await maybe_await(page.window.to_front())
        page.update()

    shutdown_started = False

    async def destroy_main_window():
        nonlocal shutdown_started
        if shutdown_started:
            return
        shutdown_started = True
        try:
            if monitor_manager:
                monitor_manager.stop_monitors()
            if tray_manager:
                tray_manager.stop()

            # Cancel an active offline synthesis before closing its parent window.
            try:
                mgr = tts_manager
            except Exception:
                mgr = None
            try:
                if mgr:
                    provider = mgr.get_provider("local_kokoro")
                    cancel = getattr(provider, "cancel_active", None)
                    if cancel:
                        await cancel(reason="shutdown")
            except Exception as ex:
                print(f"DEBUG: cancel local engine failed: {ex}")
            if os.name == "nt":
                # Flet #6428: the Windows destroy path stalls with prevent_close.
                # close() sends both changes together; ignore its echoed close event.
                page.window.prevent_close = False
                await maybe_await(page.window.close())
            else:
                await maybe_await(page.window.destroy())
        except BaseException:
            shutdown_started = False
            raise
    
    # Restart cleanup handler - stop tray and monitors before restart
    def handle_app_restart():
        print("DEBUG: Cleanup before restart...")
        if monitor_manager:
            monitor_manager.stop()
        if tray_manager:
            tray_manager.stop()
    
    settings_view.on_app_restart = handle_app_restart
    
    # Window resize handler - debounced to avoid per-frame disk writes during drag
    _resize_timer = {"task": None}
    
    def handle_resize(e):
        new_width = int(page.window.width) if page.window.width else 750
        new_height = int(page.window.height) if page.window.height else 850
        # Sync UI display immediately (cheap)
        settings_view.update_window_size_display(new_width, new_height)
        home_view.set_compact_height_layout(new_height / ui_scale.factor < 700)
        
        # Debounce disk write: cancel previous timer, start new 300ms delay
        async def _save_after_delay():
            await asyncio.sleep(0.3)
            settings_manager.set("window_width", new_width)
            settings_manager.set("window_height", new_height)
            settings_manager.save_settings()
        
        if _resize_timer["task"]:
            _resize_timer["task"].cancel()
        _resize_timer["task"] = page.run_task(_save_after_delay)
        
    page.on_resized = handle_resize
    
    # Handle when user changes size in settings UI
    def handle_window_size_from_settings(width, height):
        print(f"DEBUG: User set window size to {width}x{height} in settings")
        page.window.width = width
        page.window.height = height
        settings_manager.set("window_width", width)
        settings_manager.set("window_height", height)
        settings_manager.save_settings()
        page.update()
        
    settings_view.on_window_size_change = handle_window_size_from_settings

    # 4. Main Layout
    page.add(main_layout)
    
    # Initialize Pygame Mixer safely so missing audio hardware never crashes startup
    audio_mixer_state = {"ready": False, "error": ""}

    def ensure_audio_mixer(retry: bool = False) -> bool:
        if pygame.mixer.get_init():
            audio_mixer_state["ready"] = True
            return True
        if audio_mixer_state["ready"] and not retry:
            return False
        try:
            pygame.mixer.init()
            audio_mixer_state["ready"] = True
            audio_mixer_state["error"] = ""
            return True
        except Exception as ex:
            audio_mixer_state["ready"] = False
            audio_mixer_state["error"] = str(ex)
            print(f"DEBUG: pygame.mixer.init failed: {ex}")
            return False

    def is_mixer_busy() -> bool:
        if not pygame.mixer.get_init():
            return False
        try:
            return bool(pygame.mixer.music.get_busy())
        except Exception:
            return False

    def safe_mixer_stop() -> None:
        if not pygame.mixer.get_init():
            return
        try:
            pygame.mixer.music.stop()
        except Exception:
            pass

    def safe_mixer_unload() -> None:
        if not pygame.mixer.get_init():
            return
        try:
            pygame.mixer.music.unload()
        except Exception:
            safe_mixer_stop()

    ensure_audio_mixer(retry=True)

    background_tasks: set[asyncio.Task] = set()

    def spawn_background_task(coro):
        task = asyncio.create_task(coro)
        background_tasks.add(task)
        task.add_done_callback(background_tasks.discard)
        return task
    
    # Show UI immediately
    if (settings_manager.get("tts_engine", "edge_online") or "edge_online") != "local_kokoro":
        home_view.set_status(i18n.get("status_loading_voices"), ft.Icons.HOURGLASS_EMPTY, ft.Colors.BLUE_100)
    page.update()

    edge_voice_state = {"current": [], "loaded_from_cache": False}
    kokoro_voice_catalog = build_kokoro_v1_1_voice_catalog(i18n.current_language)

    # Make sure HomeView renders the correct catalog on first load.
    home_view.set_tts_engine(settings_manager.get("tts_engine", "edge_online") or "edge_online")
    try:
        home_view.set_local_voice_sids(
            int(settings_manager.get("local_kokoro_sid_left", 0) or 0),
            int(settings_manager.get("local_kokoro_sid_right", 0) or 0),
        )
    except Exception:
        pass

    def voice_signature(voices):
        return tuple(v.get("name") for v in voices or [])

    def reconcile_edge_catalog(voices):
        """Update saved favorites and selections after a valid online catalog arrives."""
        if not settings_manager.reconcile_edge_favorites(voices):
            show_message(i18n.get("voice_favorite_save_failed"), True)
        home_view.set_favorites(settings_manager.get_voice_favorites())

        available = {voice["name"] for voice in voices}
        changed = {}
        for side in ("left", "right"):
            setting_key = f"selected_voice_{side}"
            previous = settings_manager.get(setting_key)
            if isinstance(previous, str) and previous in available:
                continue

            selected = previous if isinstance(previous, str) else ""
            locale_match = re.search(r"\(([a-z]{2,3}-[^,]+),", selected)
            locale = locale_match.group(1) if locale_match else None
            language = locale.split("-", 1)[0] if locale else ("zh" if side == "left" else "en")
            replacement = next(
                (voice["name"] for voice in voices if locale and f"({locale}," in voice["name"]),
                None,
            ) or next(
                (voice["name"] for voice in voices if voice["lang"] == language),
                None,
            ) or (DEFAULT_VOICE if DEFAULT_VOICE in available else voices[0]["name"])
            changed[setting_key] = previous
            settings_manager.set(setting_key, replacement)

        if not changed:
            return False
        if not settings_manager.save_settings():
            for setting_key, previous in changed.items():
                settings_manager.set(setting_key, previous)
            show_message(i18n.get("voice_selection_save_failed"), True)
            return False
        show_message(i18n.get("voice_selection_unavailable"))
        return True

    async def warm_online_runtime():
        try:
            await load_edge_tts()
        except Exception as ex:
            # Optional preloading must not hide errors from a later real request.
            logging.warning("Online speech dependency preload failed: %s", ex)

    # Background refresh: check network for updates
    async def background_voice_refresh():
        try:
            # Wait a bit to not slow down startup
            await asyncio.sleep(3)
            
            # Fetch fresh data
            fresh_voices = await fetch_voices_from_network()
            current_voices = edge_voice_state["current"]
            
            # Compare with current (cache was already shown)
            if not fresh_voices:
                return
            selection_changed = reconcile_edge_catalog(fresh_voices)
            if voice_signature(fresh_voices) != voice_signature(current_voices):
                print(f"DEBUG: Voice list updated in background ({len(current_voices)} -> {len(fresh_voices)})")
                edge_voice_state["current"] = fresh_voices
                if (settings_manager.get("tts_engine", "edge_online") or "edge_online") == "edge_online":
                    home_view.populate_voices(fresh_voices, locate_selected=False)
                    page.update()
            if selection_changed and (settings_manager.get("tts_engine", "edge_online") or "edge_online") == "edge_online":
                home_view.set_selections(
                    settings_manager.get("selected_voice_left"),
                    settings_manager.get("selected_voice_right"),
                )
        except Exception as e:
            print(f"DEBUG: Background voice refresh failed: {e}")

    async def load_initial_voices():
        try:
            engine_id = settings_manager.get("tts_engine", "edge_online") or "edge_online"

            if engine_id == "local_kokoro":
                # Offline: show Kokoro voices immediately; Edge voices can be loaded later on demand.
                home_view.populate_voices(kokoro_voice_catalog)
                home_view.set_status("", None, None)
                page.update()
                home_view.focus_selected_voices()
                return

            cached_voices = get_cached_voices()
            edge_voice_state["loaded_from_cache"] = bool(cached_voices)

            if cached_voices:
                voices = cached_voices
            else:
                home_view.set_status(i18n.get("status_loading_voices_network"), ft.Icons.HOURGLASS_EMPTY, ft.Colors.BLUE_100)
                page.update()
                voices = await fetch_voices_from_network()

            if voices and not cached_voices:
                selection_changed = reconcile_edge_catalog(voices)
                if selection_changed:
                    home_view.set_selections(
                        settings_manager.get("selected_voice_left"),
                        settings_manager.get("selected_voice_right"),
                    )
            edge_voice_state["current"] = voices
            home_view.populate_voices(voices)
            home_view.set_status("", None, None)
            page.update()
            home_view.focus_selected_voices()

            if edge_voice_state["loaded_from_cache"]:
                # Warm imports off the UI thread once cached voices are visible.
                spawn_background_task(warm_online_runtime())
                spawn_background_task(background_voice_refresh())
        except Exception as e:
            home_view.set_status(i18n.get("status_loading_voices_failed", error=e), ft.Icons.ERROR_OUTLINE, ft.Colors.RED_100)
            page.update()

    page.run_task(load_initial_voices)

    
    # Mini Mode Removed - Replaced by Satellite Process logic
    # (See satellite_loop below)
        # Satellite Poll Loop
    import queue

    def get_voice_for_slot(slot, fallback_to_default=True):
        key = "selected_voice_left" if slot == "left" else "selected_voice_right"
        voice = settings_manager.get(key)
        if voice:
            return voice
        return DEFAULT_VOICE if fallback_to_default else None

    def _parse_int(value, default=0):
        try:
            return int(str(value).strip())
        except Exception:
            return default

    def get_local_sid_for_slot(slot: str) -> int:
        key = "local_kokoro_sid_left" if slot == "left" else "local_kokoro_sid_right"
        sid = _parse_int(settings_manager.get(key, 0), 0)
        return max(0, sid)

    def get_single_active_slot() -> str:
        raw = str(settings_manager.get("single_voice_active_slot", "right") or "right").strip().lower()
        return "left" if raw == "left" else "right"

    def get_active_slot_for_quick_actions() -> str:
        """
        Resolve which voice slot to use for one-click actions (selection GO, clipboard TTS, input play button).

        Even in dual-voice UI mode, users expect "the last voice they clicked" to be used when there's only one action
        button (e.g. selection GO). We persist it in `single_voice_active_slot` on every voice pick.
        """
        return get_single_active_slot()
    
    # Global generation lock: prevent concurrent synth calls and also enables "busy" checks.
    generation_lock = asyncio.Lock()
    tts_manager = TTSManager(settings_manager)

    async def handle_satellite_action(text, mode="B"):
        if not text:
            return

        # Don't queue selection-triggered generations. If the app is busy, reject fast.
        if generation_lock.locked():
            show_message(i18n.get("status_busy_generating"), bgcolor=ft.Colors.ORANGE_400)
            return
        print(f"Main: Received ACTION for '{text[:10]}', mode='{mode}'")
        
        home_view.set_input_text(text)
        if monitor_manager:
            monitor_manager.set_selection_overlay_active(False)
            monitor_manager.set_selection_generation_active(True)
        
        # In selection single mode, Satellite only sends mode="B" ("Go") but we should still respect
        # the user's active slot selection.
        if settings_manager.get("selection_dual_mode_enabled", False):
            voice_slot = "right" if mode == "B" else "left"
        else:
            voice_slot = get_active_slot_for_quick_actions()
        voice = get_voice_for_slot(voice_slot)
        
        print(f"DEBUG: Handle Action - Voice Slot: {voice_slot}, Voice: '{voice}'")

        if not voice:
            if monitor_manager:
                monitor_manager.set_selection_generation_active(False)
            show_message(i18n.get("status_no_voice_error") + f" (Mode {mode})", True)
            return
        
        try:
            monitor_manager.sat_input_q.put(("STATE", "generating"))
        except Exception:
            pass

        try:
            path, _, _ = await generate_audio_for_voice(text, voice, slot=voice_slot)
            try:
                monitor_manager.sat_input_q.put(("STATE", "success" if path else "error"))
            except Exception:
                pass
        finally:
            if monitor_manager:
                monitor_manager.set_selection_generation_active(False)

    async def satellite_loop():
        # print("DEBUG: Satellite Loop Started")
        while True:
            try:
                selection_enabled = settings_manager.get("monitor_selection_enabled", False)
                sat_queue_ready = monitor_manager and hasattr(monitor_manager, 'sat_output_q') and monitor_manager.sat_output_q

                if selection_enabled and sat_queue_ready:
                    try:
                        cmd, *args = monitor_manager.sat_output_q.get_nowait()
                        if cmd == "ACTION":
                            text = args[0]
                            mode = args[1] if len(args) > 1 else "B"
                            spawn_background_task(handle_satellite_action(text, mode=mode))
                        elif cmd == "DISMISSED":
                            if monitor_manager:
                                monitor_manager.set_selection_overlay_active(False)
                        elif cmd == "RESTORE":
                            print("Main: Restoring Window")
                            await restore_main_window()
                    except queue.Empty:
                        pass
            except Exception as e:
                print(f"DEBUG: Error in Satellite Loop: {e}")
            
            await asyncio.sleep(0.04 if settings_manager.get("monitor_selection_enabled", False) else 0.4)

    page.run_task(satellite_loop)

    # 7. Interaction Handlers
    # Playback state management
    current_audio_state = {
        "path": None,
        "timestamps": None,
        "text": None,
        # --- Audio identity (runtime-only) ---
        # Used to validate whether the current cached audio matches the current selection/engine/params.
        "engine_id": None,        # "edge_online" | "local_kokoro"
        "slot": None,             # "left" | "right" (which slot generated this audio)
        "voice": None,            # Edge voice name (online)
        "speaker_id": None,       # Kokoro sid (offline)
        "rate": None,             # "+0%"
        "volume": None,           # "+0%"
        "pitch": None,            # "+0Hz"
        "audio_text": None,       # text actually synthesized (may be a suffix in point-read)
        "full_text": None,        # full input text used for point-read mapping
        "click_tokens": None,     # offline clickable tokens [{start_char,end_char}, ...]
        "is_playing": False,
        "is_paused": False,  # Distinguish between pause and stop
        "current_sentence_index": 0,
        "current_word_index": 0,
        "text_dirty": False,  # True if user edited text after last generation
        "current_playback_start_ms": 0, # Offset to add to pygame.get_pos()
        "stop_playback_at_ms": None # If set, stop when this pos is reached
    }
    playback_monitor_state = {"run_id": 0}
    clipboard_generation_state = {"text": "", "at": 0.0}

    def sync_home_controls(*controls):
        home_view._safe_update(*controls)

    def copy_generated_file_to_clipboard(path):
        if not path or not settings_manager.get("copy_path_enabled", True):
            return False
        try:
            if monitor_manager:
                monitor_manager.suppress_clipboard(1.2)
            copy_file_to_clipboard(path)
            return True
        except Exception as ex:
            print(f"DEBUG: copy generated file failed: {ex}")
            show_message(i18n.get("status_clipboard_copy_failed", error=ex), True)
            return False

    def apply_generated_audio_result(text, voice, path, timestamps=None, autoplay=None, identity=None):
        if not path:
            return

        home_view.set_input_text(text, mark_as_generated=True)
        home_view.set_status(i18n.get("status_generated_ok"), ft.Icons.CHECK_CIRCLE_OUTLINE, ft.Colors.GREEN_100)

        current_audio_state["path"] = path
        current_audio_state["timestamps"] = timestamps
        current_audio_state["text"] = text
        # Reset offline click tokens by default; they will be rebuilt on playback when needed.
        current_audio_state["click_tokens"] = None
        current_audio_state["text_dirty"] = False
        current_audio_state["current_sentence_index"] = 0
        current_audio_state["current_word_index"] = 0
        current_audio_state["current_playback_start_ms"] = 0
        current_audio_state["stop_playback_at_ms"] = None

        if isinstance(identity, dict):
            current_audio_state["engine_id"] = identity.get("engine_id")
            current_audio_state["slot"] = identity.get("slot")
            current_audio_state["voice"] = identity.get("voice")
            current_audio_state["speaker_id"] = identity.get("speaker_id")
            current_audio_state["rate"] = identity.get("rate")
            current_audio_state["volume"] = identity.get("volume")
            current_audio_state["pitch"] = identity.get("pitch")
            current_audio_state["audio_text"] = identity.get("audio_text")
            current_audio_state["full_text"] = identity.get("full_text")

        copy_generated_file_to_clipboard(path)
        history_manager.add_record(text, voice, path)
        history_view.populate_history(history_manager.get_records())

        should_autoplay = settings_manager.get("autoplay_enabled", True) if autoplay is None else autoplay
        if should_autoplay:
            handle_play_audio({"path": path, "timestamps": timestamps, "text": text})

    async def generate_audio_for_voice(text, voice, slot="right", status_message=None, autoplay=None):
        sanitized_text = (text or "").strip()
        if not sanitized_text:
            home_view.set_status(i18n.get("status_no_text_error"), ft.Icons.WARNING_AMBER, ft.Colors.ORANGE_100)
            return None, i18n.get("status_no_text_error"), None

        selected_voice = voice or DEFAULT_VOICE
        if not selected_voice:
            home_view.set_status(i18n.get("status_no_voice_error"), ft.Icons.WARNING_AMBER, ft.Colors.ORANGE_100)
            return None, i18n.get("status_no_voice_error"), None

        effective_status = status_message or i18n.get("status_generating")
        async with generation_lock:
            home_view.set_generating_state(True)
            home_view.set_status(effective_status, ft.Icons.HOURGLASS_EMPTY, ft.Colors.BLUE_100)
            try:
                try:
                    engine_id = settings_manager.get("tts_engine", "edge_online") or "edge_online"
                    speaker_id = get_local_sid_for_slot(slot) if engine_id == "local_kokoro" else None
                    rate_str, volume_str, pitch_str = _current_params_signature()
                    request = SynthesisRequest(
                        text=sanitized_text,
                        voice=selected_voice,
                        rate=rate_str,
                        volume=volume_str,
                        pitch=pitch_str,
                        engine=engine_id,
                        speaker_id=speaker_id,
                    )
                    timeout_s = 120.0 if request.engine == "local_kokoro" else 30.0
                    result = await asyncio.wait_for(tts_manager.synthesize(request), timeout=timeout_s)
                except asyncio.TimeoutError:
                    result = None
                    path, error, timestamps = None, i18n.get("status_timeout_error", "Generation timed out"), None
                except Exception as ex:
                    result = None
                    path, error, timestamps = None, str(ex), None
                else:
                    if result and result.ok:
                        path = result.audio_path
                        timestamps = result.timestamps.to_dict() if result.timestamps else None
                        error = None
                        fallback_from = None
                        try:
                            fallback_from = (result.metadata or {}).get("fallback_from")
                        except Exception:
                            fallback_from = None

                        history_voice_label = selected_voice
                        if result.engine == "local_kokoro":
                            sid_used = None
                            try:
                                sid_used = (result.metadata or {}).get("speaker_id")
                            except Exception:
                                sid_used = None
                            if sid_used is None:
                                sid_used = speaker_id
                            speaker_name = ""
                            try:
                                speaker_name = (result.metadata or {}).get("speaker_name") or ""
                            except Exception:
                                speaker_name = ""
                            history_voice_label = (
                                f"Kokoro {speaker_name} (sid={sid_used})" if speaker_name else f"Kokoro sid={sid_used}"
                            )
                    else:
                        path = None
                        timestamps = None
                        error = (result.error if result else None) or "unknown_error"
                        fallback_from = None
                        history_voice_label = selected_voice

                if path:
                    actual_engine = (result.engine if result else None) or engine_id
                    identity = {
                        "engine_id": actual_engine,
                        "slot": slot,
                        "voice": selected_voice if actual_engine == "edge_online" else None,
                        "speaker_id": speaker_id if actual_engine == "local_kokoro" else None,
                        "rate": rate_str,
                        "volume": volume_str,
                        "pitch": pitch_str,
                        "audio_text": sanitized_text,
                        "full_text": sanitized_text,
                    }
                    apply_generated_audio_result(
                        sanitized_text,
                        history_voice_label,
                        path,
                        timestamps,
                        autoplay=autoplay,
                        identity=identity,
                    )
                    if fallback_from:
                        show_message(i18n.get("status_offline_fallback_notice"))
                else:
                    home_view.set_status(i18n.get("status_generation_failed", error=error), ft.Icons.ERROR_OUTLINE, ft.Colors.RED_100)
                    show_message(str(error or "unknown_error"), True)

                return path, error, timestamps
            finally:
                home_view.set_generating_state(False)

    def restart_playback_monitor():
        playback_monitor_state["run_id"] += 1
        run_id = playback_monitor_state["run_id"]

        async def _runner():
            await playback_monitor_loop(run_id)

        page.run_task(_runner)

    def cancel_playback_monitor():
        playback_monitor_state["run_id"] += 1

    async def handle_generate(e, voice, slot="right"):
        # Auto-clean HTML tags before processing
        home_view.clean_text_input()

        if generation_lock.locked():
            home_view.set_status(i18n.get("status_busy_generating"), ft.Icons.HOURGLASS_EMPTY, ft.Colors.BLUE_100)
            return
        
        text = home_view.get_input_text()
        if not text:
            show_message(i18n.get("status_no_text_error"), True)
            home_view.set_status(i18n.get("status_no_text_error"), ft.Icons.WARNING_AMBER, ft.Colors.ORANGE_100)
            return

        await generate_audio_for_voice(text, voice, slot=slot)

    async def handle_generate_b(e):
        # Single button uses the currently active slot; dual mode keeps explicit A/B.
        slot = "right" if settings_manager.get("dual_voice_mode_enabled", False) else get_single_active_slot()
        v = get_voice_for_slot(slot, fallback_to_default=False)
        if not v:
            show_message(i18n.get("status_no_voice_error"), True)
            return
        await handle_generate(e, v, slot=slot)

    async def handle_generate_a(e):
        # Previous Voice (A)
        v = get_voice_for_slot("left", fallback_to_default=False)
        if not v:
             show_message(i18n.get("status_no_voice_error"), True)
             return
        await handle_generate(e, v, slot="left")

    # Audio Handlers
    def handle_play_audio(e):
        path = None
        timestamps = None
        text = None
        identity = None
        update_home_overlay = True
        if isinstance(e, dict):
             path = e.get("path")
             timestamps = e.get("timestamps")
             text = e.get("text")
             identity = e.get("identity")
             update_home_overlay = e.get("update_home_overlay", True)
        
        if path and os.path.exists(path):
            if not ensure_audio_mixer(retry=True):
                msg = i18n.get("audio_device_unavailable")
                home_view.set_status(msg, ft.Icons.VOLUME_OFF, ft.Colors.ORANGE_100)
                show_message(msg, True)
                current_audio_state["is_playing"] = False
                return
            print(f"DEBUG: Playing Audio: {path}")
            try:
                # Update status
                home_view.set_status(i18n.get("status_playing"), ft.Icons.PLAY_CIRCLE_OUTLINE, ft.Colors.GREEN_100)
                path_changed = current_audio_state["path"] != path
                
                # Update state
                current_audio_state["path"] = path
                current_audio_state["is_playing"] = True
                current_audio_state["is_paused"] = False
                current_audio_state["current_word_index"] = 0
                current_audio_state["current_sentence_index"] = 0
                current_audio_state["current_playback_start_ms"] = 0 # Reset offset
                current_audio_state["stop_playback_at_ms"] = None # Reset stop constraint
                if path_changed:
                    current_audio_state["timestamps"] = None
                    current_audio_state["text"] = None
                    # Identity is unknown when switching to an arbitrary new path (e.g. playing a history record),
                    # unless the caller explicitly provides identity (e.g. offline point-read suffix).
                    current_audio_state["engine_id"] = None
                    current_audio_state["slot"] = None
                    current_audio_state["voice"] = None
                    current_audio_state["speaker_id"] = None
                    current_audio_state["rate"] = None
                    current_audio_state["volume"] = None
                    current_audio_state["pitch"] = None
                    current_audio_state["audio_text"] = None
                    current_audio_state["full_text"] = None
                    current_audio_state["click_tokens"] = None

                if isinstance(identity, dict):
                    for key in (
                        "engine_id",
                        "slot",
                        "voice",
                        "speaker_id",
                        "rate",
                        "volume",
                        "pitch",
                        "audio_text",
                        "full_text",
                        "click_tokens",
                    ):
                        if key in identity:
                            current_audio_state[key] = identity[key]
                
                if timestamps:
                    current_audio_state["timestamps"] = timestamps
                elif path_changed or not current_audio_state["timestamps"]:
                    # Try to load timestamps from file
                    current_audio_state["timestamps"] = load_timestamps(path)
                
                if text:
                    current_audio_state["text"] = text
                elif current_audio_state["timestamps"] and current_audio_state["timestamps"].get("text"):
                    current_audio_state["text"] = current_audio_state["timestamps"]["text"]

                if update_home_overlay:
                    # Set text input to read-only during playback on HomeView
                    home_view.text_input.read_only = True

                    # Show highlighted text if we have word timings; for offline Kokoro we show a clickable overlay
                    # based on tokenization (no real timestamps).
                    ts = current_audio_state["timestamps"]
                    if ts and ts.get("words"):
                        current_audio_state["click_tokens"] = None
                        home_view.show_highlighted_text(
                            current_audio_state.get("text", ""),
                            ts["words"]
                        )
                    else:
                        engine_id = current_audio_state.get("engine_id") or (settings_manager.get("tts_engine", "edge_online") or "edge_online")
                        if engine_id == "local_kokoro":
                            full_text = current_audio_state.get("full_text") or current_audio_state.get("text") or home_view.get_input_text() or ""
                            tokens = build_offline_click_tokens(full_text)
                            current_audio_state["full_text"] = full_text
                            current_audio_state["click_tokens"] = tokens
                            if tokens and len(tokens) <= MAX_HIGHLIGHT_WORDS:
                                home_view.show_highlighted_text(full_text, tokens)
                            else:
                                # Ensure overlay hidden but keep input read-only during playback.
                                try:
                                    home_view.hide_highlighted_text()
                                except Exception:
                                    pass
                                home_view.text_input.read_only = True
                                home_view.set_status(
                                    i18n.get("status_point_read_text_too_long", "正在播放...（文本过长，点读已禁用）"),
                                    ft.Icons.PLAY_CIRCLE_OUTLINE,
                                    ft.Colors.GREEN_100,
                                )
                                sync_home_controls(home_view.text_input, home_view.highlighted_text_overlay)

                    sync_home_controls(home_view.text_input)
                else:
                    # History preview: keep the user's home draft editable and unobstructed.
                    home_view.hide_highlighted_text()
                
                pygame.mixer.music.load(path)
                pygame.mixer.music.play()
                home_view.btn_play_pause.selected = True
                sync_home_controls(home_view.btn_play_pause)
                
                # Start playback monitoring
                restart_playback_monitor()
            except Exception as ex:
                print(f"Error playing: {ex}")
                home_view.set_status(i18n.get("status_play_failed", error=ex), ft.Icons.ERROR_OUTLINE, ft.Colors.RED_100)
                current_audio_state["is_playing"] = False
    
    def handle_stop_audio(e):
        safe_mixer_stop()
        cancel_playback_monitor()
        current_audio_state["is_playing"] = False
        current_audio_state["is_paused"] = False
        current_audio_state["current_sentence_index"] = 0
        current_audio_state["current_word_index"] = 0
        current_audio_state["current_playback_start_ms"] = 0
        current_audio_state["stop_playback_at_ms"] = None
        home_view.btn_play_pause.selected = False
        home_view.text_input.read_only = False
        home_view.hide_highlighted_text()  # Hide highlighting
        home_view.set_status(i18n.get("status_stopped"), ft.Icons.STOP_CIRCLE_OUTLINED, ft.Colors.GREY_200)
        sync_home_controls(home_view.btn_play_pause, home_view.text_input)
    
    async def handle_pause_resume(e):
        """Toggle play/pause state, or generate if no audio exists"""
        # Case 1: Currently playing -> pause
        if is_mixer_busy():
            pygame.mixer.music.pause()
            current_audio_state["is_paused"] = True
            home_view.btn_play_pause.selected = False
            home_view.set_status(i18n.get("status_paused"), ft.Icons.PAUSE_CIRCLE_OUTLINE, ft.Colors.AMBER_100)
            sync_home_controls(home_view.btn_play_pause)
            return
        
        # Case 2: Paused -> resume
        if current_audio_state["is_paused"]:
            if not ensure_audio_mixer(retry=True):
                show_message(i18n.get("audio_device_unavailable"), True)
                return
            pygame.mixer.music.unpause()
            current_audio_state["is_paused"] = False
            current_audio_state["is_playing"] = True
            # Resume means continue to end, so clear any existing stop constraint
            current_audio_state["stop_playback_at_ms"] = None
            
            home_view.btn_play_pause.selected = True
            home_view.set_status(i18n.get("status_playing"), ft.Icons.PLAY_CIRCLE_OUTLINE, ft.Colors.GREEN_100)
            sync_home_controls(home_view.btn_play_pause)
            return
        
        # Case 3: No audio or text changed -> need to generate first
        # Only clean text when we are going to generate (avoid mutating input during pause/resume actions).
        home_view.clean_text_input()
        text = home_view.get_input_text()
        if not text:
            home_view.set_status(i18n.get("status_no_text_error"), ft.Icons.WARNING_AMBER, ft.Colors.ORANGE_100)
            return
        
        # Check if current cached audio matches current selection/engine/params.
        has_valid_cache = is_audio_cache_valid_for_current_selection()
        
        if has_valid_cache:
            # Play from cache
            home_view.set_status(i18n.get("status_playing_cache"), ft.Icons.PLAY_CIRCLE_OUTLINE, ft.Colors.GREEN_100)
            handle_play_audio({
                "path": current_audio_state["path"], 
                "timestamps": current_audio_state["timestamps"]
            })
        else:
            # Need to generate first
            slot = get_active_slot_for_quick_actions()
            voice = get_voice_for_slot(slot)
            await generate_audio_for_voice(text, voice, slot=slot, status_message=i18n.get("status_generating"), autoplay=True)
    
    def handle_replay(e):
        """Replay from beginning"""
        if current_audio_state["path"] and os.path.exists(current_audio_state["path"]):
            current_audio_state["current_sentence_index"] = 0
            handle_play_audio({"path": current_audio_state["path"], "timestamps": current_audio_state["timestamps"]})
    
    async def ensure_audio_ready(e):
        """Helper to generate audio if missing before navigation"""
        if not current_audio_state.get("timestamps"):
             # Need to generate
             slot = get_active_slot_for_quick_actions()
             v = get_voice_for_slot(slot, fallback_to_default=False)
             if not v:
                 home_view.set_status(i18n.get("status_no_voice_error"), ft.Icons.WARNING_AMBER, ft.Colors.ORANGE_100)
                 return False
                 
             await handle_generate(e, v, slot=slot)
             
             # After generation, handle_generate starts playback from 0. 
             # We might intercept or just let it be, but we need timestamps now.
             if not current_audio_state.get("timestamps"):
                 return False
        return True

    def seek_playback_ms(target_ms: int) -> bool:
        """Best-effort seek for pygame.mixer.music across formats/builds."""
        path = current_audio_state.get("path")
        if not path or not os.path.exists(path):
            return False
        if not ensure_audio_mixer(retry=True):
            return False

        # Try pygame's play(start=...) first.
        try:
            pygame.mixer.music.play(start=target_ms / 1000.0)
            return True
        except Exception as ex:
            print(f"DEBUG: seek via play(start) failed: {ex}")

        # Fallback: reload + set_pos() (supported for MP3/OGG in many builds).
        try:
            pygame.mixer.music.stop()
        except Exception:
            pass
        try:
            pygame.mixer.music.load(path)
            pygame.mixer.music.play()
            pygame.mixer.music.set_pos(target_ms / 1000.0)
            return True
        except Exception as ex:
            print(f"DEBUG: seek via set_pos failed: {ex}")
            return False

    async def handle_prev_sentence(e):
        """Jump to previous sentence"""
        if not await ensure_audio_ready(e): return

        timestamps = current_audio_state.get("timestamps")
        if not timestamps or not timestamps.get("sentences"):
            show_message(i18n.get("status_timestamps_missing_jump"), True)
            return
        
        sentences = timestamps["sentences"]
        current_idx = current_audio_state["current_sentence_index"]
        
        # User constraint: "只播放上一句" (Only play this sentence)
        target_idx = max(0, current_idx - 1)
        sent = sentences[target_idx]
        target_ms = sent["start_ms"]
        stop_ms = sent["end_ms"]
        
        current_audio_state["current_sentence_index"] = target_idx
        current_audio_state["current_playback_start_ms"] = target_ms 
        current_audio_state["stop_playback_at_ms"] = stop_ms 
            
        try:
            if not seek_playback_ms(target_ms):
                show_message(i18n.get("status_seek_failed"), True)
                return
            
            home_view.btn_play_pause.selected = True
            sync_home_controls(home_view.btn_play_pause)
            
            # FIX: Immediate Highlight Update
            first_word_idx = -1
            if timestamps.get("words"):
                 for i, w in enumerate(timestamps["words"]):
                     if w["start_ms"] >= target_ms:
                         first_word_idx = i
                         break
            if first_word_idx != -1:
                current_audio_state["current_word_index"] = first_word_idx
                home_view.update_highlight_position(first_word_idx)
            
            # Ensure loop running
            if not current_audio_state["is_playing"]:
                current_audio_state["is_playing"] = True
                restart_playback_monitor()
                
        except Exception as ex:
            print(f"DEBUG: prev failed: {ex}")
    
    async def handle_next_sentence(e):
        """Jump to next sentence"""
        if not await ensure_audio_ready(e): return
        
        timestamps = current_audio_state.get("timestamps")
        if not timestamps or not timestamps.get("sentences"):
            show_message(i18n.get("status_timestamps_missing_jump"), True)
            return
        
        sentences = timestamps["sentences"]
        current_idx = current_audio_state["current_sentence_index"]
        
        if current_idx < len(sentences) - 1:
            target_idx = current_idx + 1
            sent = sentences[target_idx]
            
            target_ms = sent["start_ms"]
            stop_ms = sent["end_ms"]
            
            current_audio_state["current_sentence_index"] = target_idx
            current_audio_state["current_playback_start_ms"] = target_ms
            current_audio_state["stop_playback_at_ms"] = stop_ms 
            
            try:
                if not seek_playback_ms(target_ms):
                    show_message("跳转播放失败（seek 不支持/失败）。", True)
                    return

                home_view.btn_play_pause.selected = True
                sync_home_controls(home_view.btn_play_pause)
                
                # FIX: Immediate Highlight Update
                first_word_idx = -1
                if timestamps.get("words"):
                     for i, w in enumerate(timestamps["words"]):
                         if w["start_ms"] >= target_ms:
                             first_word_idx = i
                             break
                if first_word_idx != -1:
                    current_audio_state["current_word_index"] = first_word_idx
                    home_view.update_highlight_position(first_word_idx)
                
                if not current_audio_state["is_playing"]:
                    current_audio_state["is_playing"] = True
                    restart_playback_monitor()

            except Exception as ex:
                print(f"DEBUG: next failed: {ex}")

    def handle_word_jump(word_index):
        """Click to Play: Jump to the exact clicked word position"""
        timestamps = current_audio_state.get("timestamps")
        if not timestamps or not timestamps.get("words"):
            engine_id = current_audio_state.get("engine_id") or (settings_manager.get("tts_engine", "edge_online") or "edge_online")
            if engine_id != "local_kokoro":
                show_message(i18n.get("status_timestamps_missing_point_read"), True)
                return

            # Offline point-read: re-synthesize the suffix from the clicked position and play it.
            full_text = current_audio_state.get("full_text") or home_view.get_input_text() or ""
            tokens = current_audio_state.get("click_tokens") or build_offline_click_tokens(full_text)
            current_audio_state["full_text"] = full_text
            current_audio_state["click_tokens"] = tokens

            if not tokens or word_index < 0 or word_index >= len(tokens):
                return

            start_char = int(tokens[word_index].get("start_char", 0) or 0)
            if start_char < 0 or start_char >= len(full_text):
                return

            subtext = full_text[start_char:]
            if not _normalize_input_text_for_cache(subtext):
                return

            if generation_lock.locked():
                show_message(i18n.get("status_busy_generating"), bgcolor=ft.Colors.ORANGE_400)
                return

            async def _runner():
                # Stop current playback first to avoid device/state conflicts.
                try:
                    handle_stop_audio(None)
                except Exception:
                    pass

                # Acquire generation lock (busy -> reject, no queue).
                if generation_lock.locked():
                    show_message(i18n.get("status_busy_generating"), bgcolor=ft.Colors.ORANGE_400)
                    return
                try:
                    await asyncio.wait_for(generation_lock.acquire(), timeout=0.01)
                except asyncio.TimeoutError:
                    show_message(i18n.get("status_busy_generating"), bgcolor=ft.Colors.ORANGE_400)
                    return

                result = None
                path = None
                ts_payload = None
                error = None
                slot = "right"
                voice = DEFAULT_VOICE
                rate_str, volume_str, pitch_str = "+0%", "+0%", "+0Hz"
                current_engine = "edge_online"
                speaker_id = None

                try:
                    slot = get_active_slot_for_quick_actions()
                    voice = get_voice_for_slot(slot)
                    rate_str, volume_str, pitch_str = _current_params_signature()
                    current_engine = settings_manager.get("tts_engine", "edge_online") or "edge_online"
                    speaker_id = get_local_sid_for_slot(slot) if current_engine == "local_kokoro" else None

                    home_view.set_status(
                        i18n.get("status_point_read_generating", "点读：正在从所选位置生成..."),
                        ft.Icons.HOURGLASS_EMPTY,
                        ft.Colors.BLUE_100,
                    )

                    try:
                        request = SynthesisRequest(
                            text=subtext,
                            voice=voice,
                            rate=rate_str,
                            volume=volume_str,
                            pitch=pitch_str,
                            engine=current_engine,
                            speaker_id=speaker_id,
                        )
                        timeout_s = 120.0 if request.engine == "local_kokoro" else 30.0
                        result = await asyncio.wait_for(tts_manager.synthesize(request), timeout=timeout_s)
                    except asyncio.TimeoutError:
                        result = None
                        path, error, ts_payload = None, i18n.get("status_timeout_error", "Generation timed out"), None
                    except Exception as ex:
                        result = None
                        path, error, ts_payload = None, str(ex), None
                    else:
                        if result and result.ok:
                            path = result.audio_path
                            ts_payload = result.timestamps.to_dict() if result.timestamps else None
                            error = None
                        else:
                            path = None
                            ts_payload = None
                            error = (result.error if result else None) or "unknown_error"
                finally:
                    try:
                        generation_lock.release()
                    except Exception:
                        pass

                if not path:
                    home_view.set_status(i18n.get("status_point_read_failed", error=error), ft.Icons.ERROR_OUTLINE, ft.Colors.RED_100)
                    show_message(str(error or "unknown_error"), True)
                    return

                # Pass identity into handle_play_audio so path_changed doesn't clear it;
                # do not write history/clipboard for point-read.
                actual_engine = (result.engine if result else None) or current_engine
                point_read_identity = {
                    "engine_id": actual_engine,
                    "slot": slot,
                    "voice": voice if actual_engine == "edge_online" else None,
                    "speaker_id": speaker_id if actual_engine == "local_kokoro" else None,
                    "rate": rate_str,
                    "volume": volume_str,
                    "pitch": pitch_str,
                    "audio_text": subtext,
                    "full_text": full_text,
                    "click_tokens": tokens,
                }

                handle_play_audio(
                    {
                        "path": path,
                        "timestamps": ts_payload,
                        "text": full_text,
                        "identity": point_read_identity,
                    }
                )

            page.run_task(_runner)
            return
        
        if word_index < 0 or word_index >= len(timestamps["words"]): return
        target_word = timestamps["words"][word_index]
        word_ms = target_word["start_ms"]
        
        # Track sentence index for prev/next navigation
        sentences = timestamps.get("sentences", [])
        for i, sent in enumerate(sentences):
            if sent["start_ms"] <= word_ms < sent["end_ms"]:
                current_audio_state["current_sentence_index"] = i
                break
        
        # Play from exact word position (not sentence start)
        current_audio_state["current_playback_start_ms"] = word_ms
        current_audio_state["stop_playback_at_ms"] = None
        
        try:
            if not seek_playback_ms(word_ms):
                show_message(i18n.get("status_seek_failed"), True)
                return
            
            current_audio_state["is_paused"] = False
            home_view.btn_play_pause.selected = True
            sync_home_controls(home_view.btn_play_pause)
            
            # Highlight the clicked word immediately
            current_audio_state["current_word_index"] = word_index
            home_view.update_highlight_position(word_index)
            
            if not current_audio_state["is_playing"]:
                current_audio_state["is_playing"] = True
                restart_playback_monitor()
                
        except Exception as ex:
            print(f"DEBUG: jump failed: {ex}")

    home_view.on_word_click = handle_word_jump
    
    async def playback_monitor_loop(expected_run_id):
        """Monitor playback progress and update highlighting"""
        last_word_idx = -1
        
        while True:
            try:
                if expected_run_id != playback_monitor_state["run_id"]:
                    break

                # Check if we should exit the loop
                if not current_audio_state["is_playing"] and not current_audio_state["is_paused"]:
                    break
                
                # If paused, just wait
                if current_audio_state["is_paused"]:
                    await asyncio.sleep(0.1)
                    continue
                
                # Check if playback finished (not busy and not paused)
                if not is_mixer_busy() and not current_audio_state["is_paused"]:
                    # Playback finished
                    current_audio_state["is_playing"] = False
                    home_view.btn_play_pause.selected = False
                    home_view.text_input.read_only = False
                    home_view.hide_highlighted_text()  # Hide highlighting when done
                    home_view.set_status(i18n.get("status_playback_finished"), ft.Icons.CHECK_CIRCLE_OUTLINE, ft.Colors.GREEN_100)
                    sync_home_controls(home_view.btn_play_pause, home_view.text_input)
                    break
                
                # Get current position in ms
                # FIX: Add Start Offset because get_pos() returns time since play() started
                rel_ms = pygame.mixer.music.get_pos()
                if rel_ms == -1: rel_ms = 0
                pos_ms = current_audio_state.get("current_playback_start_ms", 0) + rel_ms
                
                # Check for Sentence Stop Condition
                stop_at = current_audio_state.get("stop_playback_at_ms")
                if stop_at and pos_ms >= stop_at:
                    # Pause playback as if user clicked pause
                    pygame.mixer.music.pause()
                    current_audio_state["is_paused"] = True
                    current_audio_state["stop_playback_at_ms"] = None # Clear constraint so Resume works
                    home_view.btn_play_pause.selected = False
                    home_view.set_status(i18n.get("status_paused_sentence_end"), ft.Icons.PAUSE_CIRCLE_OUTLINE, ft.Colors.AMBER_100)
                    sync_home_controls(home_view.btn_play_pause)
                    continue
                
                timestamps = current_audio_state.get("timestamps")
                if timestamps:
                    # Update current word index for highlighting
                    if timestamps.get("words"):
                        for i, word in enumerate(timestamps["words"]):
                            if word["start_ms"] <= pos_ms < word["end_ms"]:
                                if i != last_word_idx:
                                    current_audio_state["current_word_index"] = i
                                    home_view.update_highlight_position(i)
                                    last_word_idx = i
                                break
                    
                    # Update current sentence index
                    if timestamps.get("sentences"):
                        for i, sent in enumerate(timestamps["sentences"]):
                            if sent["start_ms"] <= pos_ms < sent["end_ms"]:
                                current_audio_state["current_sentence_index"] = i
                                break
                
            except Exception as ex:
                print(f"DEBUG: Playback monitor error: {ex}")
            
            await asyncio.sleep(0.05)  # 50ms update interval

    # Bindings
    def bind_async(handler):
        def _wrapped(e):
            async def _runner():
                result = handler(e)
                if inspect.isawaitable(result):
                    await result
            page.run_task(_runner)
        return _wrapped

    home_view.btn_gen_a.on_click = bind_async(handle_generate_a)
    home_view.btn_gen_b.on_click = bind_async(handle_generate_b)
    home_view.btn_stop.on_click = handle_stop_audio
    home_view.btn_replay.on_click = handle_replay
    home_view.btn_play_pause.on_click = bind_async(handle_pause_resume)
    home_view.btn_prev_sentence.on_click = bind_async(handle_prev_sentence)
    home_view.btn_next_sentence.on_click = bind_async(handle_next_sentence)
    
    # Voice Selection Handler
    # Voice Selection Handler
    def handle_voice_selected(e):
        payload = e.control.data if isinstance(e.control.data, dict) else {"name": e.control.data, "side": "right"}
        new_voice = payload.get("name")
        voice_side = payload.get("side") or "right"
        engine_id = settings_manager.get("tts_engine", "edge_online") or "edge_online"
        active_slot = get_single_active_slot()

        if engine_id == "local_kokoro":
            sid = payload.get("sid")
            try:
                sid_int = int(sid) if sid is not None else None
            except Exception:
                sid_int = None
            if sid_int is None:
                return

            key = "local_kokoro_sid_left" if voice_side == "left" else "local_kokoro_sid_right"
            current_sid = get_local_sid_for_slot(voice_side)
            if sid_int == current_sid and active_slot == voice_side:
                print(f"Selected same Kokoro sid on {voice_side}, no change.")
                return

            settings_manager.set(key, sid_int)
            # Track last active slot even in dual mode for quick actions (selection GO, clipboard TTS, etc.)
            settings_manager.set("single_voice_active_slot", voice_side)
            settings_manager.save_settings()
            print(f"Kokoro sid slot updated: {voice_side}={sid_int}")
            home_view.set_single_active_slot(voice_side)
            home_view.set_local_voice_sids(get_local_sid_for_slot("left"), get_local_sid_for_slot("right"))
            page.update()
            return

        key = "selected_voice_left" if voice_side == "left" else "selected_voice_right"
        current_voice = (settings_manager.get(key) or "").strip()

        if not new_voice:
            return
        new_voice = str(new_voice).strip()
        if new_voice == current_voice and active_slot == voice_side:
            print(f"Selected same voice on {voice_side}, no change.")
            return

        settings_manager.set(key, new_voice)
        # Track last active slot even in dual mode for quick actions (selection GO, clipboard TTS, etc.)
        settings_manager.set("single_voice_active_slot", voice_side)
        settings_manager.save_settings()

        print(f"Voice Slot Updated: {voice_side}='{new_voice}'")

        home_view.set_single_active_slot(voice_side)
        home_view.set_selections(get_voice_for_slot("left"), get_voice_for_slot("right"))
        page.update()

    home_view.on_voice_selected = handle_voice_selected

    def handle_local_sid_changed(side: str, raw_value: str):
        raw = str(raw_value or "").strip()
        if not raw:
            return
        if not raw.isdigit():
            return

        sid = _parse_int(raw, 0)
        sid = max(0, sid)
        key = "local_kokoro_sid_left" if side == "left" else "local_kokoro_sid_right"
        if sid == get_local_sid_for_slot(side):
            return

        settings_manager.set(key, sid)
        settings_manager.save_settings()
        home_view.set_local_voice_sids(get_local_sid_for_slot("left"), get_local_sid_for_slot("right"))
        page.update()

    def _current_params_signature() -> tuple[str, str, str]:
        """Return current (rate, volume, pitch) in the same normalized format as synthesis requests."""
        rate = f"{int(home_view.rate_slider.value):+d}%"
        volume = f"{int(home_view.volume_slider.value):+d}%"
        pitch = "+0Hz"
        return rate, volume, pitch

    def _normalize_input_text_for_cache(text: str) -> str:
        # Keep consistent with TTS layer normalization to avoid false cache misses on whitespace.
        return sanitize_text(text or "")

    def is_audio_cache_valid_for_current_selection() -> bool:
        """Whether current_audio_state can be played as-is for the *current* active slot selection."""
        path = current_audio_state.get("path")
        if not path or not os.path.exists(path):
            return False

        expected_engine = settings_manager.get("tts_engine", "edge_online") or "edge_online"
        expected_slot = get_active_slot_for_quick_actions()
        expected_voice = get_voice_for_slot(expected_slot, fallback_to_default=False)
        expected_sid = get_local_sid_for_slot(expected_slot) if expected_engine == "local_kokoro" else None
        expected_rate, expected_volume, expected_pitch = _current_params_signature()
        expected_text = _normalize_input_text_for_cache(home_view.get_input_text() or "")

        cached_engine = current_audio_state.get("engine_id")
        cached_text = _normalize_input_text_for_cache(
            current_audio_state.get("full_text")
            or current_audio_state.get("text")
            or ""
        )

        if cached_engine != expected_engine:
            return False
        if cached_text != expected_text:
            return False
        if (current_audio_state.get("rate") or "") != expected_rate:
            return False
        if (current_audio_state.get("volume") or "") != expected_volume:
            return False
        if (current_audio_state.get("pitch") or "") != expected_pitch:
            return False

        if expected_engine == "edge_online":
            return (current_audio_state.get("voice") or "") == (expected_voice or "")

        if expected_engine == "local_kokoro":
            try:
                raw_cached_sid = current_audio_state.get("speaker_id")
                cached_sid = int(raw_cached_sid) if raw_cached_sid is not None else -1
            except Exception:
                cached_sid = -1
            try:
                expected_sid_i = int(expected_sid) if expected_sid is not None else -1
            except Exception:
                expected_sid_i = -1
            return cached_sid == expected_sid_i

        return False

    def build_offline_click_tokens(text_value: str) -> list[dict]:
        """
        Lightweight tokenizer for offline point-read UI (no real timestamps).

        - CJK: one character per token (enables "click a character").
        - Alnum runs: grouped as a token.
        - Punctuation/spaces are left as gaps (rendered but not clickable).
        """
        tokens: list[dict] = []
        s = text_value or ""
        i = 0
        n = len(s)
        while i < n:
            ch = s[i]
            if ch.isspace():
                i += 1
                continue
            if "\u4e00" <= ch <= "\u9fff":
                tokens.append({"start_char": i, "end_char": i + 1, "text": ch})
                i += 1
                continue
            if ch.isalnum():
                j = i + 1
                while j < n and s[j].isalnum():
                    j += 1
                tokens.append({"start_char": i, "end_char": j, "text": s[i:j]})
                i = j
                continue
            i += 1
        return tokens

    home_view.on_local_sid_changed = handle_local_sid_changed

    # Pin Toggle Handler (Always on Top) with persistence
    def handle_pin_toggle(is_pinned):
        print(f"DEBUG: Pin Toggle Requested -> {is_pinned}")
        
        # Use new Flet API
        page.window.always_on_top = is_pinned
        
        # Save state to settings
        settings_manager.set("pin_enabled", is_pinned)
        settings_manager.save_settings()
        
        page.update()
        print(f"DEBUG: Pin Status Now -> {page.window.always_on_top}")
    
    home_view.on_pin_toggle = handle_pin_toggle
    
    # Restore pin state from settings
    saved_pin = settings_manager.get("pin_enabled", False)
    if saved_pin:
        page.window.always_on_top = True
        home_view.btn_pin.selected = True
        page.update()

    # History Handlers
    def _is_same_audio_path(path_a, path_b) -> bool:
        if not path_a or not path_b:
            return False
        try:
            return os.path.normcase(os.path.abspath(str(path_a))) == os.path.normcase(os.path.abspath(str(path_b)))
        except Exception:
            return str(path_a) == str(path_b)

    def handle_history_play(record):
        if not record:
            return
        path = record.get("path")
        if not path or not os.path.exists(path):
            show_message(i18n.get("history_audio_missing"), True)
            history_manager.remove_record(record)
            history_view.populate_history(history_manager.get_records())
            return
        # Preview history audio without overwriting the user's draft in HomeView.
        handle_play_audio({
            "path": path,
            "text": record.get("text"),
            "update_home_overlay": False,
        })

    def handle_history_load_to_home(record):
        if not record:
            return
        home_view.set_input_text(record.get("text", ""), mark_as_generated=False)
        set_active_view(0)
        show_message(i18n.get("history_loaded_to_home"))

    def handle_history_copy_audio(record):
        if not record:
            return
        path = record.get("path")
        if not path or not os.path.exists(path):
            show_message(i18n.get("history_audio_missing"), True)
            history_manager.remove_record(record)
            history_view.populate_history(history_manager.get_records())
            return
        try:
            if monitor_manager:
                monitor_manager.suppress_clipboard(1.2)
            copy_file_to_clipboard(path)
            show_message(i18n.get("history_audio_copied"))
        except Exception as ex:
            show_message(i18n.get("status_clipboard_copy_failed", error=ex), True)

    def handle_history_delete(record):
        if not record:
            return
        is_current_audio = _is_same_audio_path(record.get("path"), current_audio_state.get("path"))
        # Only stop/unload playback when deleting the currently loaded audio file.
        if is_current_audio:
            handle_stop_audio(None)
            current_audio_state["path"] = None
            current_audio_state["timestamps"] = None
            current_audio_state["text"] = None
            safe_mixer_unload()

        if not history_manager.remove_record(record):
            history_view.populate_history(history_manager.get_records())
            show_message(i18n.get("history_delete_failed"), True)
            return

        history_view.populate_history(history_manager.get_records())
        show_message(i18n.get("history_deleted"))

    def handle_history_clear():
        print("DEBUG: handle_history_clear TRIGGERED")
        try:
             # Stop playback first
             handle_stop_audio(None)
             current_audio_state["path"] = None
             current_audio_state["timestamps"] = None
             current_audio_state["text"] = None
             safe_mixer_unload()
             safe_mixer_stop()

             if not history_manager.clear_records():
                 history_view.populate_history(history_manager.get_records())
                 page.update()
                 show_message(i18n.get("history_clear_failed"), True)
                 return
             print("DEBUG: Manager cleared.")
             
             # Force UI Refresh
             new_records = history_manager.get_records()
             print(f"DEBUG: Repopulating with {len(new_records)} records")
             history_view.populate_history(new_records)
             page.update()
             show_message(i18n.get("history_cleared"))
             
        except Exception as ex:
             print(f"ERROR in handle_history_clear: {ex}")
             show_message(i18n.get("history_clear_error", error=ex), True)

    history_view.on_play_audio = handle_history_play
    history_view.on_load_to_home = handle_history_load_to_home
    history_view.on_copy_audio = handle_history_copy_audio
    history_view.on_delete_item = handle_history_delete
    history_view.on_clear_all = handle_history_clear

    def handle_selection_text(text, source="selection"):
        if not text:
            return

        async def _runner():
            home_view.set_input_text(text)

        page.run_task(_runner)

    def handle_monitored_text(text, source="clipboard"):
        if not text:
            return
        async def _runner():
            if generation_lock.locked():
                print("DEBUG: clipboard generation ignored because generation is busy")
                show_message(i18n.get("status_clipboard_busy_skipped"), bgcolor=ft.Colors.ORANGE_400)
                return
            home_view.set_input_text(text)
            now = time.monotonic()
            if text == clipboard_generation_state["text"] and now - clipboard_generation_state["at"] < 1.2:
                print("DEBUG: duplicate clipboard generation ignored")
                return
            clipboard_generation_state["text"] = text
            clipboard_generation_state["at"] = now
            slot = get_active_slot_for_quick_actions()
            voice = get_voice_for_slot(slot)
            await generate_audio_for_voice(text, voice, slot=slot, status_message=i18n.get("status_generating_clipboard"))

        page.run_task(_runner)

    monitor_manager = MonitorManager(
        on_clipboard_change=handle_monitored_text,
        on_selection_captured=handle_selection_text,
        on_selection_trigger=lambda pos: threading.Thread(
            target=monitor_manager.simulate_copy,
            args=(pos,),
            daemon=True,
        ).start()
    )
    monitor_manager.start_monitors() 

    # Tray Logic
    async def hide_main_window():
        page.window.visible = False
        page.update()

    def on_tray_show_hide():
        if page.window.visible:
            page.run_task(hide_main_window)
            return
        page.run_task(restore_main_window)
        
    def on_tray_exit():
        page.run_task(destroy_main_window)

    def ensure_tray_manager():
        nonlocal tray_manager
        if tray_manager is None:
            tray_manager = TrayIconManager(on_show_hide=on_tray_show_hide, on_exit=on_tray_exit)
        return tray_manager

    def sync_tray_icon():
        if settings_manager.get("minimize_to_tray", False):
            ensure_tray_manager().start()
        elif tray_manager:
            tray_manager.stop()

    sync_tray_icon()



    # Window Events
    page.window.prevent_close = True # Handle close manually

    def window_event(e):
        if e.data == "close" and shutdown_started:
            return
        if e.data == "close":
            if settings_manager.get("minimize_to_tray", False):
                print("DEBUG: Window Close -> Hiding to Tray")
                page.window.visible = False
                page.update()
            else:
                on_tray_exit()
        elif e.data == "minimize":
             if settings_manager.get("minimize_to_tray", False):
                 print("DEBUG: Window Minimized -> Hiding to Tray")
                 page.window.visible = False
                 page.update()
             else:
                 print("DEBUG: Window Minimized -> Taskbar (Normal)")
                 pass

    page.window.on_event = window_event
    
    # Settings Handler
    def handle_save_settings(settings_dict):
        old_engine = settings_manager.get("tts_engine", "edge_online") or "edge_online"
        old_ui_scale_percent = normalize_ui_scale_percent(
            settings_manager.get("ui_scale_percent", 100)
        )
        print("DEBUG: Saving Settings:", settings_dict)
        for k, v in settings_dict.items():
            settings_manager.set(k, v)
        settings_manager.save_settings()

        if "appearance_mode" in settings_dict:
            page.theme_mode = (
                ft.ThemeMode.DARK
                if settings_dict["appearance_mode"] == "dark"
                else ft.ThemeMode.LIGHT
            )
            refresh_navigation_styles()
            home_view.refresh_theme()

        if "ui_scale_percent" in settings_dict:
            new_ui_scale_percent = normalize_ui_scale_percent(settings_dict["ui_scale_percent"])
            if new_ui_scale_percent != old_ui_scale_percent:
                show_message(i18n.get("ui_scale_restart_message"))
        
        # Apply immediate effects checks
        monitor_manager.start_monitors() # Will adjust/stop based on new flags
        sync_tray_icon()
        
        # Update dual mode
        is_dual = settings_manager.get("dual_voice_mode_enabled", False)
        home_view.set_dual_mode(is_dual)
        home_view.set_single_active_slot(get_single_active_slot())

        if "tts_engine" in settings_dict:
            new_engine = settings_manager.get("tts_engine", "edge_online") or "edge_online"

            # Engine switch should stop playback and clear current audio cache,
            # otherwise users may mistake the last-generated audio as "still using the old engine".
            if old_engine != new_engine:
                safe_mixer_stop()
                safe_mixer_unload()
                cancel_playback_monitor()
                current_audio_state.update(
                    {
                        "path": None,
                        "timestamps": None,
                        "text": None,
                        "is_playing": False,
                        "is_paused": False,
                        "current_sentence_index": 0,
                        "current_word_index": 0,
                        "text_dirty": True,
                        "current_playback_start_ms": 0,
                        "stop_playback_at_ms": None,
                    }
                )
                try:
                    home_view.hide_highlighted_text()
                except Exception:
                    pass
                home_view.btn_play_pause.selected = False
                home_view.text_input.read_only = False
                sync_home_controls(home_view.btn_play_pause, home_view.text_input)
                home_view.set_status(i18n.get("status_engine_switched"), ft.Icons.INFO_OUTLINE, ft.Colors.BLUE_100)

            home_view.set_tts_engine(new_engine)

            if new_engine == "local_kokoro":
                home_view.populate_voices(kokoro_voice_catalog)
                home_view.set_local_voice_sids(get_local_sid_for_slot("left"), get_local_sid_for_slot("right"))
            else:
                # Switch back to Edge voices.
                if edge_voice_state.get("current"):
                    home_view.populate_voices(edge_voice_state["current"])
                else:
                    page.run_task(load_initial_voices)
                home_view.set_selections(get_voice_for_slot("left"), get_voice_for_slot("right"))

            if new_engine == "local_kokoro" and not settings_manager.get("local_engine_ready", False):
                show_message(i18n.get("status_offline_not_ready_hint"), True)

        refresh_local_engine_status_ui()
        
        page.update()

    settings_view.on_save_settings = handle_save_settings

    # Keyboard shortcut: Ctrl+Enter generates audio from HomeView
    def handle_keyboard_event(e: ft.KeyboardEvent):
        if getattr(e, "ctrl", False) and str(getattr(e, "key", "")).lower() == "enter":
            if nav_state["index"] == 0:
                page.run_task(lambda: handle_generate_b(e))

    page.on_keyboard_event = handle_keyboard_event

    page.update()

    # Load Initial History
    history_view.populate_history(history_manager.get_records())
    
    # Init Views state
    is_dual = settings_manager.get("dual_voice_mode_enabled", False)
    home_view.set_dual_mode(is_dual)
    home_view.set_tts_engine(settings_manager.get("tts_engine", "edge_online") or "edge_online")
    home_view.set_single_active_slot(get_single_active_slot())
    home_view.set_local_voice_sids(get_local_sid_for_slot("left"), get_local_sid_for_slot("right"))
    home_view.set_selections(
        get_voice_for_slot("left"),
        get_voice_for_slot("right")
    )
    settings_view.set_values(settings_manager.settings)
    refresh_local_engine_status_ui()
    
    page.update()

if __name__ == "__main__":
    multiprocessing.freeze_support()
    ft.app(target=main)
