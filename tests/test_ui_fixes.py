import ast
import asyncio
import copy
import os
import queue
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parents[1]
APP_ROOT = PROJECT_ROOT / "Anki-TTS-Flet"
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

import flet as ft

from config.ui_scale import UiScale
from core.satellite import SatelliteWindow, clamp_window_position, format_tk_geometry
from ui.history_view import HistoryView
from ui.home_view import HomeView
from ui.settings_view import SettingsView
from utils.i18n import i18n


def _extract_main_functions(*names):
    tree = ast.parse((APP_ROOT / "main.py").read_text(encoding="utf-8"))
    main_fn = next(n for n in tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name == "main")
    defs = {n.name: n for n in main_fn.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    module = ast.Module(body=[copy.deepcopy(defs[name]) for name in names], type_ignores=[])
    ast.fix_missing_locations(module)
    return compile(module, "main_extracted", "exec")


def dummy_page(theme_mode=ft.ThemeMode.LIGHT):
    return SimpleNamespace(theme_mode=theme_mode, update=lambda: None)


class HomeViewUiFixesTests(unittest.TestCase):
    def test_offline_expand_collapse_does_not_revive_online_filters_row(self):
        home = HomeView(dummy_page())
        for control in (
            home.text_input, home.text_input_stack, home.text_input_wrapper,
            home.text_input_container, home.btn_expand_collapse,
            home.content, home,
        ):
            control.update = mock.Mock()

        home.set_tts_engine("local_kokoro")
        self.assertFalse(home.filters_row.visible)
        self.assertTrue(home.rate_slider.disabled)
        self.assertTrue(home.volume_slider.disabled)

        home._toggle_expand_collapse(None)
        self.assertFalse(home.filters_row.visible)
        self.assertFalse(home.voice_area.visible)

        home._toggle_expand_collapse(None)
        self.assertFalse(home.filters_row.visible)
        self.assertTrue(home.voice_area.visible)

    def test_compact_height_expand_avoids_scroll_conflict_and_restores_on_collapse(self):
        home = HomeView(dummy_page(), UiScale(80))
        for control in (
            home.text_input, home.text_input_stack, home.text_input_wrapper,
            home.text_input_container, home.btn_expand_collapse,
            home.content, home,
        ):
            control.update = mock.Mock()

        home.set_compact_height_layout(True)
        self.assertEqual(home.content.scroll, ft.ScrollMode.AUTO)

        home._toggle_expand_collapse(None)
        self.assertIsNone(home.content.scroll)

        home._toggle_expand_collapse(None)
        self.assertEqual(home.content.scroll, ft.ScrollMode.AUTO)

    def test_dark_mode_status_bar_highlight_and_theme_refresh(self):
        page = dummy_page(ft.ThemeMode.LIGHT)
        home = HomeView(page)
        home.populate_voices([
            {"name": "zh-a", "lang": "zh-CN", "region": "CN"},
            {"name": "en-b", "lang": "en-US", "region": "US"},
        ])
        home.set_dual_mode(True)
        home.set_selections("zh-a", "en-b")
        home.set_status("Playing", ft.Icons.PLAY_CIRCLE_OUTLINE, ft.Colors.GREEN_100)
        home.show_highlighted_text("hello", [{"text": "hello", "start_char": 0, "end_char": 5}])
        home.update_highlight_position(0)

        self.assertEqual(home.status_bar.bgcolor, ft.Colors.GREEN_100)
        self.assertEqual(home._word_containers[0].bgcolor, ft.Colors.AMBER_200)
        self.assertEqual(home.list_left.controls[1].content.bgcolor, ft.Colors.INDIGO_50)

        page.theme_mode = ft.ThemeMode.DARK
        home.refresh_theme()

        self.assertEqual(home.status_bar.bgcolor, ft.Colors.GREEN_900)
        self.assertEqual(home.status_bar.content.controls[1].color, "#F8FAFC")
        self.assertEqual(home._word_containers[0].bgcolor, ft.Colors.AMBER_800)
        self.assertEqual(home.list_left.controls[1].content.bgcolor, ft.Colors.INDIGO_900)

    def test_voice_search_favorites_only_and_filter_persistence(self):
        home = HomeView(dummy_page())
        persisted_filters = []
        home.on_language_filter_changed = lambda side, val: persisted_filters.append((side, val))
        home.set_language_filters("ja", "en")
        home.set_favorites({"edge_online:ja-nanami"})
        home.populate_voices([
            {"name": "zh-xiaoxiao", "display_name": "Xiaoxiao", "lang": "zh", "region": "CN"},
            {"name": "ja-nanami", "display_name": "Nanami", "lang": "ja", "region": "JP"},
            {"name": "ja-keita", "display_name": "Keita", "lang": "ja", "region": "JP"},
            {"name": "en-jenny", "display_name": "Jenny", "lang": "en", "region": "US"},
        ])

        self.assertEqual(home.lang_dropdown_left.value, "ja")
        self.assertEqual(home.lang_dropdown_right.value, "en")

        # Search filters voices by name
        home.voice_search_input.value = "nanami"
        home._on_voice_search_changed(SimpleNamespace(control=home.voice_search_input))
        self.assertEqual(len(home.list_left.controls), 2)  # 1 region header + 1 voice

        # Favorites only filter
        home.voice_search_input.value = ""
        home._on_voice_search_changed(SimpleNamespace(control=home.voice_search_input))
        home._on_toggle_favorites_only(None)
        self.assertEqual(len(home.list_left.controls), 2)
        self.assertEqual(home.list_left.controls[1].content.data["name"], "ja-nanami")
        self.assertEqual(len(home.list_right.controls), 0)

        # Changing filter emits persistence callback
        home.lang_dropdown_left.value = "zh"
        home._on_filter_change("left")
        self.assertEqual(persisted_filters, [("left", "zh")])

    def test_voice_search_box_and_settings_inputs_scale_compactly_across_70_100_150(self):
        for percent in (70, 100, 150):
            with self.subTest(percent=percent):
                scale = UiScale(percent)
                home = HomeView(dummy_page(), scale)
                settings = SettingsView(dummy_page(), scale)

                self.assertIsInstance(home.voice_search_input.prefix_icon, ft.Icon)
                self.assertEqual(home.voice_search_input.prefix_icon.size, scale.px(16))
                self.assertEqual(
                    home.voice_search_input.prefix_icon_size_constraints,
                    ft.BoxConstraints(min_width=scale.px(30), min_height=scale.px(28)),
                )
                self.assertTrue(home.voice_search_input.dense)

                for field in (
                    settings.ui_scale_input,
                    settings.window_width_input,
                    settings.window_height_input,
                    settings.max_files_input,
                ):
                    self.assertTrue(field.dense)
                # Native switches and sliders remain preserved
                self.assertIsInstance(settings.theme_switch, ft.Switch)
                self.assertEqual(settings.theme_switch.scale.scale, scale.factor)
                self.assertIsInstance(home.rate_slider, ft.Slider)


class HistoryAndSettingsUiFixesTests(unittest.TestCase):
    def test_history_refresh_texts_updates_rendered_rows_and_exposes_load_and_copy(self):
        original_lang = i18n.current_language
        try:
            i18n.set_language("zh")
            view = HistoryView(dummy_page(), UiScale(120))
            loaded = []
            copied = []
            view.on_load_to_home = loaded.append
            view.on_copy_audio = copied.append
            record = {"text": "sample", "voice": "v", "timestamp": 1, "path": "a.mp3"}
            view.populate_history([record])

            action_row = view.history_list.controls[0].content.controls[2]
            play_btn, load_btn, copy_btn, del_btn = action_row.controls
            self.assertEqual(play_btn.text, i18n.get("history_rec_play"))
            load_btn.on_click(None)
            copy_btn.on_click(None)
            self.assertEqual(loaded, [record])
            self.assertEqual(copied, [record])

            i18n.set_language("en")
            view.refresh_texts()
            action_row_en = view.history_list.controls[0].content.controls[2]
            self.assertEqual(action_row_en.controls[0].text, "Play")
            self.assertEqual(action_row_en.controls[3].text, "Delete")
        finally:
            i18n.set_language(original_lang)

    def test_settings_numeric_validation_and_scaled_dropdown_options(self):
        scale = UiScale(140)
        settings = SettingsView(dummy_page(), scale)
        saved = []
        resized = []
        settings.on_save_settings = saved.append
        settings.on_window_size_change = lambda w, h: resized.append((w, h))

        # Scaled option text style and dialog paddings
        self.assertEqual(settings.language_dropdown.options[0].text_style.size, scale.font(14))
        self.assertEqual(settings.language_dropdown.item_height, scale.px(48, minimum=48))
        self.assertEqual(settings.ui_scale_input.suffix_style.size, scale.font(14))
        self.assertEqual(settings.local_engine_uninstall_confirm.actions_padding, scale.px(8))

        # Invalid & out-of-range max_files clamped and written back
        settings.max_files_input.value = "9999"
        settings._on_max_files_changed(None)
        self.assertEqual(settings.max_files_input.value, "500")
        self.assertEqual(saved[-1]["max_audio_files"], 500)

        settings.max_files_input.value = "abc"
        settings._on_max_files_changed(None)
        self.assertEqual(settings.max_files_input.value, "500")

        # Window size clamped and written back
        settings.window_width_input.value = "100"
        settings.window_height_input.value = "99999"
        settings._on_window_size_changed(None)
        self.assertEqual(resized[-1], (400, 2160))
        self.assertEqual(settings.window_width_input.value, "400")
        self.assertEqual(settings.window_height_input.value, "2160")


class MainCallbackUiFixesTests(unittest.IsolatedAsyncioTestCase):
    def test_show_message_uses_page_open_with_scaled_snackbar(self):
        opened = []
        page = SimpleNamespace(open=opened.append, update=mock.Mock())
        env = {"ft": ft, "page": page, "font": UiScale(120).font}
        exec(_extract_main_functions("show_message"), env)

        env["show_message"]("Saved!", is_error=False)
        self.assertEqual(len(opened), 1)
        snack = opened[0]
        self.assertIsInstance(snack, ft.SnackBar)
        self.assertEqual(snack.content.value, "Saved!")
        self.assertEqual(snack.content.size, UiScale(120).font(14))
        self.assertEqual(snack.content.color, ft.Colors.WHITE)
        self.assertFalse(hasattr(page, "snack_bar"))

    def test_single_voice_mode_switches_active_slot_when_clicking_already_selected_other_side(self):
        state = {
            "tts_engine": "edge_online",
            "selected_voice_left": "VoiceLeft",
            "selected_voice_right": "VoiceRight",
            "local_kokoro_sid_left": 1,
            "local_kokoro_sid_right": 2,
            "single_voice_active_slot": "right",
        }
        settings_mgr = SimpleNamespace(
            get=lambda k, d=None: state.get(k, d),
            set=lambda k, v: state.__setitem__(k, v),
            save_settings=mock.Mock(return_value=True),
        )
        home_view = SimpleNamespace(
            set_single_active_slot=mock.Mock(),
            set_selections=mock.Mock(),
            set_local_voice_sids=mock.Mock(),
        )
        page = SimpleNamespace(update=mock.Mock())
        env = {
            "settings_manager": settings_mgr,
            "home_view": home_view,
            "page": page,
            "get_single_active_slot": lambda: state["single_voice_active_slot"],
            "get_local_sid_for_slot": lambda side: state[f"local_kokoro_sid_{side}"],
            "get_voice_for_slot": lambda side: state[f"selected_voice_{side}"],
            "print": lambda *a: None,
        }
        exec(_extract_main_functions("handle_voice_selected"), env)

        # Online mode: click left column's already-selected voice while active slot is right
        env["handle_voice_selected"](SimpleNamespace(control=SimpleNamespace(data={"name": "VoiceLeft", "side": "left"})))
        self.assertEqual(state["single_voice_active_slot"], "left")
        home_view.set_single_active_slot.assert_called_with("left")

        # Offline Kokoro mode: click right column's already-selected sid while active slot is left
        state["tts_engine"] = "local_kokoro"
        home_view.set_single_active_slot.reset_mock()
        env["handle_voice_selected"](SimpleNamespace(control=SimpleNamespace(data={"name": "af_sol", "sid": 2, "side": "right"})))
        self.assertEqual(state["single_voice_active_slot"], "right")
        home_view.set_single_active_slot.assert_called_with("right")

    def test_history_preview_preserves_home_draft_and_unrelated_delete_preserves_playback(self):
        with tempfile.TemporaryDirectory() as tmp:
            audio_a = Path(tmp) / "a.mp3"
            audio_b = Path(tmp) / "b.mp3"
            audio_a.write_bytes(b"a")
            audio_b.write_bytes(b"b")

            draft_calls = []
            play_calls = []
            stop_calls = []
            unload_calls = []
            active_views = []
            messages = []
            current_audio_state = {"path": str(audio_a), "timestamps": {}, "text": "A"}
            records = [
                {"text": "Old A", "path": str(audio_a)},
                {"text": "Old B", "path": str(audio_b)},
            ]

            def remove_rec(rec):
                if rec in records:
                    records.remove(rec)
                    return True
                return False

            env = {
                "os": os,
                "i18n": i18n,
                "current_audio_state": current_audio_state,
                "home_view": SimpleNamespace(set_input_text=lambda t, **kw: draft_calls.append((t, kw))),
                "history_manager": SimpleNamespace(remove_record=remove_rec, get_records=lambda: list(records)),
                "history_view": SimpleNamespace(populate_history=mock.Mock()),
                "handle_play_audio": play_calls.append,
                "handle_stop_audio": lambda _: stop_calls.append("stop"),
                "safe_mixer_unload": lambda: unload_calls.append("unload"),
                "set_active_view": active_views.append,
                "show_message": lambda msg, *a, **kw: messages.append(msg),
            }
            exec(
                _extract_main_functions(
                    "_is_same_audio_path",
                    "handle_history_play",
                    "handle_history_load_to_home",
                    "handle_history_delete",
                ),
                env,
            )

            # 1. History play must NOT overwrite HomeView draft
            env["handle_history_play"](records[1])
            self.assertEqual(draft_calls, [])
            self.assertEqual(play_calls[-1]["path"], str(audio_b))
            self.assertFalse(play_calls[-1]["update_home_overlay"])

            # 2. Explicit Load to Home writes text and switches to HomeView
            env["handle_history_load_to_home"](records[1])
            self.assertEqual(draft_calls, [("Old B", {"mark_as_generated": False})])
            self.assertEqual(active_views, [0])

            # 3. Playing A, deleting unrelated B must NOT stop or unload playback
            env["handle_history_delete"](records[1])
            self.assertEqual(stop_calls, [])
            self.assertEqual(unload_calls, [])
            self.assertEqual(current_audio_state["path"], str(audio_a))

            # 4. Deleting currently playing A stops and unloads playback
            env["handle_history_delete"](records[0])
            self.assertEqual(stop_calls, ["stop"])
            self.assertEqual(unload_calls, ["unload"])
            self.assertIsNone(current_audio_state["path"])

    async def test_clipboard_monitor_shows_notice_when_generation_busy(self):
        lock = asyncio.Lock()
        await lock.acquire()
        messages = []
        scheduled = []

        env = {
            "ft": ft,
            "i18n": i18n,
            "generation_lock": lock,
            "show_message": lambda msg, **kw: messages.append((msg, kw)),
            "page": SimpleNamespace(run_task=lambda fn: scheduled.append(fn())),
            "home_view": SimpleNamespace(set_input_text=mock.Mock()),
            "clipboard_generation_state": {"text": "", "at": 0.0},
            "get_active_slot_for_quick_actions": lambda: "right",
            "get_voice_for_slot": lambda slot: "v",
            "generate_audio_for_voice": mock.AsyncMock(),
            "print": lambda *a: None,
        }
        exec(_extract_main_functions("handle_monitored_text"), env)
        env["handle_monitored_text"]("new copied text")
        for coro in scheduled:
            await coro

        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0][0], i18n.get("status_clipboard_busy_skipped"))
        env["home_view"].set_input_text.assert_not_called()


class SatelliteUiFixesTests(unittest.TestCase):
    def test_clamp_window_position_keeps_overlay_within_bounds(self):
        # Primary monitor 1920x1080
        self.assertEqual(clamp_window_position(100, -20, 80, 80, (0, 0, 1920, 1080)), (100, 0))
        self.assertEqual(clamp_window_position(1900, 1050, 80, 80, (0, 0, 1920, 1080)), (1840, 1000))
        # Left secondary monitor (-1920..0)
        self.assertEqual(clamp_window_position(-1950, 50, 80, 80, (-1920, 0, 1920, 1080)), (-1920, 50))

    def test_satellite_cancels_stale_state_timer_on_new_show_and_scales_geometry(self):
        class FakeRoot:
            def __init__(self):
                self.scheduled = {}
                self.cancelled = []
                self.next_id = 1
                self.last_geometry = None
                self.withdrawn = 0
                self.deiconified = 0

            def after(self, delay, fn):
                tid = f"t{self.next_id}"
                self.next_id += 1
                self.scheduled[tid] = (delay, fn)
                return tid

            def after_cancel(self, tid):
                self.cancelled.append(tid)
                self.scheduled.pop(tid, None)

            def geometry(self, spec):
                self.last_geometry = spec

            def withdraw(self):
                self.withdrawn += 1

            def deiconify(self):
                self.deiconified += 1

        sat = SatelliteWindow.__new__(SatelliteWindow)
        sat.input_queue = queue.Queue()
        sat.output_queue = queue.Queue()
        sat.root = FakeRoot()
        sat.canvas = SimpleNamespace(config=lambda **kw: None, itemconfigure=lambda *a, **kw: None, itemconfig=lambda *a, **kw: None)
        sat.circle_main = 1
        sat.circle_a = 2
        sat.circle_b = 3
        sat.single_width = 120
        sat.dual_width = 210
        sat.width = 120
        sat.height = 120
        sat.is_dual = False
        sat.is_visible = False
        sat.idle_timer = None
        sat.state_timer = None
        sat.current_text = ""
        sat.return_focus_hwnd = 0
        sat._get_virtual_screen_bounds = lambda: (0, 0, 1920, 1080)

        # 1. SHOW schedules idle timer and clamps negative Y
        sat.input_queue.put(("SHOW", "hello", 100, -30, False, 0))
        sat.check_queue()
        self.assertEqual(sat.root.last_geometry, "120x120+100+0")
        self.assertTrue(sat.is_visible)

        # 2. STATE error schedules tracked state_timer
        sat.input_queue.put(("STATE", "error"))
        sat.check_queue()
        stale_error_timer = sat.state_timer
        self.assertIsNotNone(stale_error_timer)

        # 3. New SHOW before error timer fires must cancel the stale error timer
        sat.input_queue.put(("SHOW", "world", 500, 300, False, 0))
        sat.check_queue()
        self.assertIn(stale_error_timer, sat.root.cancelled)
        self.assertIsNone(sat.state_timer)
        self.assertTrue(sat.is_visible)

        # 4. If hidden already, incoming STATE must NOT schedule any timer
        sat.is_visible = False
        sat.input_queue.put(("STATE", "error"))
        sat.check_queue()
        self.assertIsNone(sat.state_timer)

    def test_negative_virtual_screen_coordinates_use_top_left_tk_anchor(self):
        self.assertEqual(format_tk_geometry(-500, -100, 80, 80), "80x80+-500+-100")
        self.assertEqual(format_tk_geometry(-500, 120), "+-500+120")

        class FakeRoot:
            def __init__(self):
                self.last_geometry = None
                self._x = -500
                self._y = -100

            def after(self, delay, fn):
                return "t1"

            def after_cancel(self, tid):
                pass

            def geometry(self, spec):
                self.last_geometry = spec

            def deiconify(self):
                pass

            def winfo_x(self):
                return self._x

            def winfo_y(self):
                return self._y

        sat = SatelliteWindow.__new__(SatelliteWindow)
        sat.input_queue = queue.Queue()
        sat.output_queue = queue.Queue()
        sat.root = FakeRoot()
        sat.canvas = SimpleNamespace(
            config=lambda **kw: None,
            itemconfigure=lambda *a, **kw: None,
            itemconfig=lambda *a, **kw: None,
        )
        sat.circle_main = 1
        sat.circle_a = 2
        sat.circle_b = 3
        sat.single_width = 120
        sat.dual_width = 210
        sat.width = 120
        sat.height = 120
        sat.is_dual = False
        sat.is_visible = False
        sat.idle_timer = None
        sat.state_timer = None
        sat.current_text = ""
        sat.return_focus_hwnd = 0
        # Multi-monitor desktop with a secondary screen to the left and above primary
        sat._get_virtual_screen_bounds = lambda: (-1920, -1080, 1920, 1080)

        sat.input_queue.put(("SHOW", "neg", -500, -100, False, 0))
        sat.check_queue()
        self.assertEqual(sat.root.last_geometry, "120x120+-500+-100")

        sat.x = 10
        sat.y = 10
        sat.do_move(SimpleNamespace(x=-10, y=0))
        self.assertEqual(sat.root.last_geometry, "+-520+-110")

    def test_real_tk_geometry_places_window_at_negative_coordinates(self):
        import tkinter as tk

        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")

        try:
            root.overrideredirect(True)
            root.attributes("-alpha", 0.0)
            root.geometry(format_tk_geometry(-500, -100, 80, 80))
            root.deiconify()
            root.update()
            self.assertEqual((root.winfo_x(), root.winfo_y()), (-500, -100))

            root.geometry(format_tk_geometry(-320, 40))
            root.update()
            self.assertEqual((root.winfo_x(), root.winfo_y()), (-320, 40))
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
