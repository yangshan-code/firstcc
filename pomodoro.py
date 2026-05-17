#!/usr/bin/env python3
"""桌面番茄钟 — 仅使用 Python 标准库 (tkinter)。"""

import sys
import tkinter as tk
from tkinter import font as tkfont
from tkinter import messagebox
import threading
import time
from typing import Optional

try:
    import winsound
except ImportError:
    winsound = None  # type: ignore


# 默认时长（秒）
DEFAULT_WORK = 25 * 60
DEFAULT_SHORT = 5 * 60
DEFAULT_LONG = 15 * 60
POMODOROS_BEFORE_LONG = 4

# 配色
COLORS = {
    "bg": "#1e1e2e",
    "surface": "#313244",
    "text": "#cdd6f4",
    "muted": "#a6adc8",
    "accent": "#f38ba8",
    "work": "#89b4fa",
    "short": "#a6e3a1",
    "long": "#cba6f7",
    "button": "#45475a",
    "button_hover": "#585b70",
}


class PomodoroApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("番茄钟")
        self.root.configure(bg=COLORS["bg"])
        self.root.resizable(False, False)
        self.root.minsize(360, 480)

        self.work_secs = DEFAULT_WORK
        self.short_secs = DEFAULT_SHORT
        self.long_secs = DEFAULT_LONG

        self._remaining = self.work_secs
        self._total = self.work_secs
        self._running = False
        self._stop_event = threading.Event()
        self._timer_thread: Optional[threading.Thread] = None
        self._pomodoro_count = 0
        self._phase = "work"  # work | short | long

        self._build_ui()
        self._update_display()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        pad = {"padx": 20, "pady": 8}

        title_font = tkfont.Font(family="Segoe UI", size=14, weight="bold")
        time_font = tkfont.Font(family="Consolas", size=56, weight="bold")
        label_font = tkfont.Font(family="Segoe UI", size=11)
        btn_font = tkfont.Font(family="Segoe UI", size=11, weight="bold")

        header = tk.Frame(self.root, bg=COLORS["bg"])
        header.pack(fill="x", **pad)

        self.phase_label = tk.Label(
            header,
            text="专注时间",
            font=title_font,
            fg=COLORS["work"],
            bg=COLORS["bg"],
        )
        self.phase_label.pack()

        self.time_label = tk.Label(
            self.root,
            text="25:00",
            font=time_font,
            fg=COLORS["text"],
            bg=COLORS["bg"],
        )
        self.time_label.pack(pady=(10, 4))

        self.count_label = tk.Label(
            self.root,
            text="已完成 0 个番茄",
            font=label_font,
            fg=COLORS["muted"],
            bg=COLORS["bg"],
        )
        self.count_label.pack()

        # 进度条
        bar_frame = tk.Frame(self.root, bg=COLORS["bg"])
        bar_frame.pack(fill="x", padx=40, pady=16)
        self.progress_bg = tk.Canvas(
            bar_frame, height=8, bg=COLORS["surface"], highlightthickness=0
        )
        self.progress_bg.pack(fill="x")
        self.progress_fg = self.progress_bg.create_rectangle(
            0, 0, 0, 8, fill=COLORS["work"], outline=""
        )

        # 控制按钮
        btn_frame = tk.Frame(self.root, bg=COLORS["bg"])
        btn_frame.pack(pady=8)

        self.start_btn = self._make_button(
            btn_frame, "开始", self._toggle, btn_font, COLORS["accent"]
        )
        self.start_btn.pack(side="left", padx=6)

        self.reset_btn = self._make_button(
            btn_frame, "重置", self._reset, btn_font, COLORS["button"]
        )
        self.reset_btn.pack(side="left", padx=6)

        self.skip_btn = self._make_button(
            btn_frame, "跳过", self._skip, btn_font, COLORS["button"]
        )
        self.skip_btn.pack(side="left", padx=6)

        # 模式切换
        mode_frame = tk.Frame(self.root, bg=COLORS["bg"])
        mode_frame.pack(pady=12)

        tk.Label(
            mode_frame,
            text="切换模式",
            font=label_font,
            fg=COLORS["muted"],
            bg=COLORS["bg"],
        ).pack()

        modes = tk.Frame(mode_frame, bg=COLORS["bg"])
        modes.pack(pady=6)

        for text, phase, color in (
            ("专注", "work", COLORS["work"]),
            ("短休", "short", COLORS["short"]),
            ("长休", "long", COLORS["long"]),
        ):
            b = self._make_button(
                modes,
                text,
                lambda p=phase: self._set_phase(p, reset_timer=True),
                btn_font,
                color,
                width=8,
            )
            b.pack(side="left", padx=4)

        # 时长设置
        settings = tk.LabelFrame(
            self.root,
            text=" 时长（分钟） ",
            font=label_font,
            fg=COLORS["muted"],
            bg=COLORS["bg"],
            labelanchor="n",
        )
        settings.pack(fill="x", padx=24, pady=(8, 20))

        row = tk.Frame(settings, bg=COLORS["bg"])
        row.pack(pady=8)

        self._spin_vars: dict[str, tk.StringVar] = {}
        for label, key, default in (
            ("专注", "work", 25),
            ("短休", "short", 5),
            ("长休", "long", 15),
        ):
            f = tk.Frame(row, bg=COLORS["bg"])
            f.pack(side="left", expand=True)
            tk.Label(f, text=label, font=label_font, fg=COLORS["text"], bg=COLORS["bg"]).pack()
            var = tk.StringVar(value=str(default))
            self._spin_vars[key] = var
            spin = tk.Spinbox(
                f,
                from_=1,
                to=120,
                width=4,
                textvariable=var,
                font=label_font,
                justify="center",
                command=self._apply_settings,
            )
            spin.pack(pady=4)
            spin.bind("<Return>", lambda _e: self._apply_settings())
            spin.bind("<FocusOut>", lambda _e: self._apply_settings())

    def _make_button(
        self,
        parent: tk.Misc,
        text: str,
        command,
        fnt: tkfont.Font,
        bg: str,
        width: int = 10,
    ) -> tk.Button:
        btn = tk.Button(
            parent,
            text=text,
            font=fnt,
            fg=COLORS["text"],
            bg=bg,
            activebackground=COLORS["button_hover"],
            activeforeground=COLORS["text"],
            relief="flat",
            width=width,
            padx=8,
            pady=6,
            cursor="hand2",
            command=command,
        )
        btn.bind("<Enter>", lambda _e: btn.configure(bg=COLORS["button_hover"]))
        btn.bind("<Leave>", lambda _e: btn.configure(bg=bg))
        return btn

    def _phase_info(self) -> tuple[str, str, int]:
        if self._phase == "short":
            return "短休息", COLORS["short"], self.short_secs
        if self._phase == "long":
            return "长休息", COLORS["long"], self.long_secs
        return "专注时间", COLORS["work"], self.work_secs

    def _apply_settings(self) -> None:
        if self._running:
            return
        try:
            w = max(1, int(self._spin_vars["work"].get()))
            s = max(1, int(self._spin_vars["short"].get()))
            l = max(1, int(self._spin_vars["long"].get()))
        except ValueError:
            return
        self.work_secs = w * 60
        self.short_secs = s * 60
        self.long_secs = l * 60
        _, _, total = self._phase_info()
        self._total = total
        self._remaining = total
        self._update_display()

    def _set_phase(self, phase: str, reset_timer: bool = False) -> None:
        if self._running:
            self._pause()
        self._phase = phase
        name, color, total = self._phase_info()
        self.phase_label.configure(text=name, fg=color)
        if reset_timer:
            self._total = total
            self._remaining = total
            self._update_display()

    def _format_time(self, seconds: int) -> str:
        m, s = divmod(max(0, seconds), 60)
        return f"{m:02d}:{s:02d}"

    def _update_display(self) -> None:
        self.time_label.configure(text=self._format_time(self._remaining))
        self.count_label.configure(
            text=f"已完成 {self._pomodoro_count} 个番茄 · 每 {POMODOROS_BEFORE_LONG} 个长休"
        )
        name, color, _ = self._phase_info()
        self.phase_label.configure(text=name, fg=color)

        self.progress_bg.update_idletasks()
        w = self.progress_bg.winfo_width()
        if w < 2:
            w = 280
        frac = 0 if self._total == 0 else self._remaining / self._total
        fill_w = max(0, int(w * (1 - frac)))
        self.progress_bg.coords(self.progress_fg, 0, 0, fill_w, 8)
        self.progress_bg.itemconfigure(self.progress_fg, fill=color)

    def _toggle(self) -> None:
        if self._running:
            self._pause()
        else:
            self._apply_settings()
            self._start()

    def _start(self) -> None:
        self._running = True
        self._stop_event.clear()
        self.start_btn.configure(text="暂停")
        self._timer_thread = threading.Thread(target=self._timer_loop, daemon=True)
        self._timer_thread.start()

    def _pause(self) -> None:
        self._running = False
        self._stop_event.set()
        self.start_btn.configure(text="开始")

    def _reset(self) -> None:
        was_running = self._running
        if was_running:
            self._pause()
        self._apply_settings()
        _, _, total = self._phase_info()
        self._total = total
        self._remaining = total
        self._update_display()
        if was_running:
            self._start()

    def _skip(self) -> None:
        if self._running:
            self._pause()
        self._on_phase_complete()

    def _timer_loop(self) -> None:
        while self._running and not self._stop_event.is_set():
            if self._remaining <= 0:
                self.root.after(0, self._on_phase_complete)
                return
            time.sleep(1)
            if self._stop_event.is_set():
                return
            self._remaining -= 1
            self.root.after(0, self._update_display)
        self.root.after(0, lambda: self.start_btn.configure(text="开始"))

    def _play_done_sound(self) -> None:
        if winsound is not None:
            try:
                winsound.MessageBeep(winsound.MB_ICONASTERISK)
            except Exception:
                self.root.bell()
        else:
            self.root.bell()

    def _on_phase_complete(self) -> None:
        self._running = False
        self._stop_event.set()
        self.start_btn.configure(text="开始")
        self._play_done_sound()

        if self._phase == "work":
            self._pomodoro_count += 1
            if self._pomodoro_count % POMODOROS_BEFORE_LONG == 0:
                next_phase = "long"
                msg = "专注完成！该长休息了。"
            else:
                next_phase = "short"
                msg = "专注完成！休息一下。"
        else:
            next_phase = "work"
            msg = "休息结束，继续专注吧。"

        self.root.attributes("-topmost", True)
        self.root.after(100, lambda: self.root.attributes("-topmost", False))
        if messagebox.askokcancel("番茄钟", f"{msg}\n\n点击确定开始下一阶段。"):
            self._set_phase(next_phase, reset_timer=True)
            self._start()
        else:
            self._set_phase(next_phase, reset_timer=True)
            self._update_display()

    def _on_close(self) -> None:
        self._pause()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    if sys.platform == "win32":
        try:
            from ctypes import windll

            windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    PomodoroApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
