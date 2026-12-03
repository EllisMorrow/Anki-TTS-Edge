import tkinter as tk
import multiprocessing
import queue
import time
import sys
import ctypes

# Fix High DPI on Windows
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass


def _normalize_scale_factor(ui_scale_percent) -> float:
    try:
        percent = int(ui_scale_percent)
    except (TypeError, ValueError):
        percent = 100
    percent = max(30, min(200, percent))
    return percent / 100.0


def format_tk_geometry(
    x: int,
    y: int,
    width: int | None = None,
    height: int | None = None,
) -> str:
    """Format Tk geometry anchored to top-left virtual-screen coordinates.

    Tk interprets '-X' as an offset from the right edge, whereas '+-X' keeps
    the '+' left-edge anchor and moves the window to negative coordinate -X
    (e.g. a secondary monitor positioned to the left of or above the primary).
    """
    pos = f"+{int(x)}+{int(y)}"
    if width is not None and height is not None:
        return f"{int(width)}x{int(height)}{pos}"
    return pos


def clamp_window_position(
    x: int,
    y: int,
    width: int,
    height: int,
    bounds: tuple[int, int, int, int],
) -> tuple[int, int]:
    """Clamp (x, y) so a width x height overlay stays fully inside screen bounds (left, top, right, bottom)."""
    left, top, right, bottom = bounds
    max_x = max(left, right - width)
    max_y = max(top, bottom - height)
    clamped_x = max(left, min(int(x), max_x))
    clamped_y = max(top, min(int(y), max_y))
    return clamped_x, clamped_y


class SatelliteWindow:
    def __init__(
        self,
        input_queue: multiprocessing.Queue,
        output_queue: multiprocessing.Queue,
        ui_scale_percent: int = 100,
    ):
        self.input_queue = input_queue
        self.output_queue = output_queue
        self.user32 = ctypes.windll.user32
        self.scale = _normalize_scale_factor(ui_scale_percent)

        self.root = tk.Tk()

        # Window Configuration
        self.root.overrideredirect(True)  # Frameless
        self.root.attributes("-topmost", True)  # Always on top
        self.root.attributes("-transparentcolor", "black")  # Transparency Key
        self.root.config(bg="black")  # Background to be transparent

        def s(val: float) -> int:
            return max(1, int(round(val * self.scale)))

        self._s = s
        self.single_width = s(80)
        self.dual_width = s(140)
        self.width = self.single_width
        self.height = s(80)
        self._dual_split_x = s(70)
        font_size = max(8, int(round(12 * self.scale)))

        # Canvas
        self.canvas = tk.Canvas(
            self.root, width=self.width, height=self.height, bg="black", highlightthickness=0
        )
        self.canvas.pack()

        # Items (Created dynamically or toggled)
        self.is_dual = False
        self.is_visible = False

        # Single Dot (Center)
        self.circle_main = self.canvas.create_oval(
            s(10), s(10), s(70), s(70), fill="#2196F3", outline="", tags="single"
        )
        self.text_main = self.canvas.create_text(
            s(40), s(40), text="Go", fill="white", font=("Arial", font_size, "bold"), tags="single"
        )

        # Dual Dots (Left A, Right B) - Initially Hidden
        self.circle_a = self.canvas.create_oval(
            s(5), s(10), s(65), s(70), fill="#3F51B5", outline="", state="hidden", tags="dual"
        )
        self.text_a = self.canvas.create_text(
            s(35), s(40), text="A", fill="white", font=("Arial", font_size, "bold"), state="hidden", tags="dual"
        )

        self.circle_b = self.canvas.create_oval(
            s(75), s(10), s(135), s(70), fill="#009688", outline="", state="hidden", tags="dual"
        )
        self.text_b = self.canvas.create_text(
            s(105), s(40), text="B", fill="white", font=("Arial", font_size, "bold"), state="hidden", tags="dual"
        )

        # Drag Logic
        self.canvas.bind("<ButtonPress-1>", self.start_move)
        self.canvas.bind("<B1-Motion>", self.do_move)

        # Click Logic
        self.canvas.bind("<ButtonRelease-1>", self.on_click)
        self.canvas.bind("<Double-Button-1>", self.on_double_click)

        # Timers
        self.idle_timer = None
        self.state_timer = None
        self.last_action_time = 0

        # Initial Hide
        self.root.withdraw()

        # Polling Loop
        self.current_text = ""
        self.return_focus_hwnd = 0
        self.root.after(20, self.check_queue)

    def _get_virtual_screen_bounds(self) -> tuple[int, int, int, int]:
        try:
            left = int(self.user32.GetSystemMetrics(76))    # SM_XVIRTUALSCREEN
            top = int(self.user32.GetSystemMetrics(77))     # SM_YVIRTUALSCREEN
            width = int(self.user32.GetSystemMetrics(78))   # SM_CXVIRTUALSCREEN
            height = int(self.user32.GetSystemMetrics(79))  # SM_CYVIRTUALSCREEN
            if width > 0 and height > 0:
                return left, top, left + width, top + height
        except Exception:
            pass
        return 0, 0, int(self.root.winfo_screenwidth()), int(self.root.winfo_screenheight())

    def start_move(self, event):
        self.x = event.x
        self.y = event.y
        self._cancel_all_timers()

    def do_move(self, event):
        deltax = event.x - self.x
        deltay = event.y - self.y
        x = self.root.winfo_x() + deltax
        y = self.root.winfo_y() + deltay
        clamped_x, clamped_y = clamp_window_position(
            x, y, self.width, self.height, self._get_virtual_screen_bounds()
        )
        self.root.geometry(format_tk_geometry(clamped_x, clamped_y))

    def on_click(self, event):
        if hasattr(self, "x") and abs(event.x - self.x) < 14 and abs(event.y - self.y) < 14:
            now = time.time()
            if now - self.last_action_time < 0.25:
                return
            self.last_action_time = now
            self._cancel_all_timers()

            mode = "B"  # Default (Single/Main)

            if self.is_dual:
                if event.x < self._dual_split_x:
                    mode = "A"
                    self.canvas.itemconfig(self.circle_a, fill="#4CAF50")
                else:
                    mode = "B"
                    self.canvas.itemconfig(self.circle_b, fill="#4CAF50")
            else:
                self.canvas.itemconfig(self.circle_main, fill="#4CAF50")

            print(f"Satellite: Clicked Mode {mode}! Sending ACTION")
            self.output_queue.put(("ACTION", self.current_text, mode))
            self.is_visible = False
            self.root.withdraw()
            self._restore_focus()

    def on_double_click(self, event):
        self.output_queue.put(("RESTORE",))

    def _restore_focus(self):
        hwnd = int(self.return_focus_hwnd or 0)
        if not hwnd:
            return
        try:
            if self.user32.IsWindow(hwnd):
                self.user32.ShowWindow(hwnd, 5)
                self.user32.SetForegroundWindow(hwnd)
        except Exception:
            pass

    def _start_idle_timer(self):
        self._cancel_idle_timer()
        self.idle_timer = self.root.after(5000, self._auto_hide)

    def _cancel_idle_timer(self):
        if self.idle_timer:
            try:
                self.root.after_cancel(self.idle_timer)
            except Exception:
                pass
            self.idle_timer = None

    def _cancel_state_timer(self):
        if self.state_timer:
            try:
                self.root.after_cancel(self.state_timer)
            except Exception:
                pass
            self.state_timer = None

    def _cancel_all_timers(self):
        self._cancel_idle_timer()
        self._cancel_state_timer()

    def _auto_hide(self):
        print("Satellite: Auto-hiding due to inactivity")
        self._cancel_all_timers()
        self.is_visible = False
        self.root.withdraw()
        self.output_queue.put(("DISMISSED",))

    def _hide_after_error(self):
        self.state_timer = None
        if not self.is_visible:
            return
        self._cancel_idle_timer()
        self.is_visible = False
        self.root.withdraw()
        self.output_queue.put(("DISMISSED",))

    def set_mode(self, is_dual):
        if self.is_dual == is_dual:
            return

        self.is_dual = is_dual
        if is_dual:
            self.width = self.dual_width
            self.canvas.config(width=self.width)
            self.canvas.itemconfigure("single", state="hidden")
            self.canvas.itemconfigure("dual", state="normal")
        else:
            self.width = self.single_width
            self.canvas.config(width=self.width)
            self.canvas.itemconfigure("single", state="normal")
            self.canvas.itemconfigure("dual", state="hidden")

    def check_queue(self):
        try:
            while True:
                cmd, *args = self.input_queue.get_nowait()
                if cmd == "SHOW":
                    if len(args) >= 5:
                        text, x, y, is_dual, focus_hwnd = args[:5]
                    elif len(args) == 4:
                        text, x, y, is_dual = args
                        focus_hwnd = 0
                    else:
                        text, x, y = args
                        is_dual = False
                        focus_hwnd = 0

                    self._cancel_all_timers()
                    self.current_text = text
                    self.return_focus_hwnd = focus_hwnd or 0

                    self.set_mode(is_dual)
                    clamped_x, clamped_y = clamp_window_position(
                        int(x), int(y), self.width, self.height, self._get_virtual_screen_bounds()
                    )
                    self.root.geometry(format_tk_geometry(clamped_x, clamped_y, self.width, self.height))
                    self.root.deiconify()
                    self.is_visible = True

                    # Reset Colors
                    self.canvas.itemconfig(self.circle_main, fill="#2196F3")
                    self.canvas.itemconfig(self.circle_a, fill="#3F51B5")
                    self.canvas.itemconfig(self.circle_b, fill="#009688")

                    self._start_idle_timer()

                elif cmd == "HIDE":
                    self._cancel_all_timers()
                    self.is_visible = False
                    self.root.withdraw()
                    self._restore_focus()
                    self.output_queue.put(("DISMISSED",))

                elif cmd == "UPDATE_TEXT":
                    if args:
                        self.current_text = args[0]

                elif cmd == "STATE":
                    state_type = args[0] if args else ""
                    self._cancel_state_timer()
                    if not self.is_visible:
                        continue
                    if state_type == "success":
                        color = "#F44336"
                        if self.is_dual:
                            self.canvas.itemconfig(self.circle_a, fill=color)
                            self.canvas.itemconfig(self.circle_b, fill=color)
                        else:
                            self.canvas.itemconfig(self.circle_main, fill=color)
                        self.state_timer = self.root.after(1000, self._reset_state)
                    elif state_type == "error":
                        color = "#FF9800"
                        if self.is_dual:
                            self.canvas.itemconfig(self.circle_a, fill=color)
                            self.canvas.itemconfig(self.circle_b, fill=color)
                        else:
                            self.canvas.itemconfig(self.circle_main, fill=color)
                        self.state_timer = self.root.after(2000, self._hide_after_error)

                elif cmd == "EXIT":
                    self._cancel_all_timers()
                    self.root.destroy()
                    return
        except queue.Empty:
            pass
        except Exception as e:
            print(f"Satellite check_queue error: {e}")
        self.root.after(20, self.check_queue)

    def _reset_state(self):
        self.state_timer = None
        if not self.is_visible:
            return
        self.canvas.itemconfig(self.circle_main, fill="#2196F3")
        self.canvas.itemconfig(self.circle_a, fill="#3F51B5")
        self.canvas.itemconfig(self.circle_b, fill="#009688")
        self._start_idle_timer()

    def run(self):
        self.root.mainloop()


def run_satellite(input_q, output_q, ui_scale_percent: int = 100):
    app = SatelliteWindow(input_q, output_q, ui_scale_percent=ui_scale_percent)
    app.run()


if __name__ == "__main__":
    iq = multiprocessing.Queue()
    oq = multiprocessing.Queue()
    p = multiprocessing.Process(target=run_satellite, args=(iq, oq))
    p.start()
    time.sleep(2)
    iq.put(("SHOW", "Hello World", 500, 500))
    time.sleep(5)
    iq.put(("EXIT",))
