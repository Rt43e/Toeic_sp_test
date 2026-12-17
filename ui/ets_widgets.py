from __future__ import annotations

import tkinter as tk
from typing import Callable, Optional

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk

# Signature ETS TOEIC Speaking colors matched from user reference screenshots
ETS_CREAM_BG = "#FBF2D5"
ETS_WHITE_BG = "#FFFFFF"
ETS_BLACK = "#000000"
ETS_TEXT_DARK = "#141414"
ETS_BLUE_BTN = "#0D3478"
ETS_BLUE_BTN_HOVER = "#17489E"


def _make_gradient_image(width: int, height: int) -> Image.Image:
    """Create the iconic ETS horizontal blue -> violet -> burgundy gradient bar."""
    w = max(2, width)
    h = max(2, height)
    img = Image.new("RGB", (w, h))
    draw = ImageDraw.Draw(img)

    # Color stops: left deep blue -> mid muted purple -> right deep burgundy
    c_left = (10, 82, 148)     # #0A5294
    c_mid = (79, 55, 114)      # #4F3772
    c_right = (128, 12, 46)    # #800C2E

    for x in range(w):
        t = x / (w - 1)
        if t < 0.5:
            u = t * 2.0
            r = int(c_left[0] + (c_mid[0] - c_left[0]) * u)
            g = int(c_left[1] + (c_mid[1] - c_left[1]) * u)
            b = int(c_left[2] + (c_mid[2] - c_left[2]) * u)
        else:
            u = (t - 0.5) * 2.0
            r = int(c_mid[0] + (c_right[0] - c_mid[0]) * u)
            g = int(c_mid[1] + (c_right[1] - c_mid[1]) * u)
            b = int(c_mid[2] + (c_right[2] - c_mid[2]) * u)
        draw.line([(x, 0), (x, h)], fill=(r, g, b))
    return img


class ETSHeaderBar(tk.Frame):
    """Official ETS-style gradient top bar with centered title and beveled Volume button."""

    def __init__(
        self,
        master,
        title: str = "",
        initial_volume: float = 0.85,
        on_volume_change: Optional[Callable[[float], None]] = None,
        initial_crowd_volume: Optional[float] = None,
        on_crowd_volume_change: Optional[Callable[[float], None]] = None,
        left_button_text: Optional[str] = None,
        on_left_click: Optional[Callable[[], None]] = None,
        height: int = 62,
    ) -> None:
        super().__init__(master, height=height, bd=0, highlightthickness=0)
        self.pack_propagate(False)
        self._title = title
        self._volume = initial_volume
        self._on_volume_change = on_volume_change
        self._crowd_volume = initial_crowd_volume
        self._on_crowd_volume_change = on_crowd_volume_change
        self._height = height
        self._photo: Optional[ImageTk.PhotoImage] = None
        self._popup: Optional[tk.Toplevel] = None

        self.canvas = tk.Canvas(self, height=height, bd=0, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)

        self._bg_item = self.canvas.create_image(0, 0, anchor="nw")
        self._title_item = self.canvas.create_text(
            500,
            height // 2,
            text=title,
            fill="#FFFFFF",
            font=("Segoe UI", 14, "bold"),
            anchor="center",
        )

        # Optional left button (e.g., Home / Exit)
        self._left_win = None
        if left_button_text and on_left_click:
            left_btn = tk.Button(
                self.canvas,
                text=left_button_text,
                command=on_left_click,
                bg="#0B3B75",
                fg="#FFFFFF",
                activebackground="#174E94",
                activeforeground="#FFFFFF",
                font=("Segoe UI", 10, "bold"),
                relief="raised",
                bd=2,
                padx=12,
                pady=4,
                cursor="hand2",
            )
            self._left_win = self.canvas.create_window(18, height // 2, anchor="w", window=left_btn)

        # Iconic ETS dark-blue beveled Volume button on the right
        self.vol_btn = tk.Button(
            self.canvas,
            text="Volume  🔊",
            command=self._toggle_volume_popup,
            bg=ETS_BLUE_BTN,
            fg="#FFFFFF",
            activebackground=ETS_BLUE_BTN_HOVER,
            activeforeground="#FFFFFF",
            font=("Segoe UI", 10, "bold"),
            relief="raised",
            bd=3,
            padx=12,
            pady=4,
            cursor="hand2",
        )
        self._vol_win = self.canvas.create_window(980, height // 2, anchor="e", window=self.vol_btn)

        self.canvas.bind("<Configure>", self._on_resize)

    def _on_resize(self, event) -> None:
        w = max(200, event.width)
        h = max(40, event.height)
        img = _make_gradient_image(w, h)
        self._photo = ImageTk.PhotoImage(img)
        self.canvas.itemconfig(self._bg_item, image=self._photo)
        self.canvas.coords(self._title_item, w // 2, h // 2)
        self.canvas.coords(self._vol_win, w - 20, h // 2)
        if self._left_win is not None:
            self.canvas.coords(self._left_win, 18, h // 2)

    def set_title(self, text: str) -> None:
        self._title = text
        self.canvas.itemconfig(self._title_item, text=text)

    def _toggle_volume_popup(self) -> None:
        if self._popup is not None and self._popup.winfo_exists():
            self._popup.destroy()
            self._popup = None
            return

        popup = tk.Toplevel(self)
        popup.overrideredirect(True)
        popup.configure(bg="#FFFFFF", highlightbackground="#0D3478", highlightthickness=2)
        self._popup = popup

        has_crowd = self._crowd_volume is not None and self._on_crowd_volume_change is not None
        x = self.vol_btn.winfo_rootx() - 75
        y = self.vol_btn.winfo_rooty() + self.vol_btn.winfo_height() + 4
        popup_h = 148 if has_crowd else 78
        popup.geometry(f"210x{popup_h}+{x}+{y}")

        lbl = tk.Label(
            popup,
            text=f"Main Volume: {int(self._volume * 100)}%",
            bg="#FFFFFF",
            fg="#111111",
            font=("Segoe UI", 10, "bold"),
        )
        lbl.pack(pady=(8, 2))

        def _on_slide(val) -> None:
            self._volume = float(val) / 100.0
            lbl.config(text=f"Main Volume: {int(self._volume * 100)}%")
            if self._on_volume_change:
                self._on_volume_change(self._volume)

        slider = tk.Scale(
            popup,
            from_=0,
            to=100,
            orient="horizontal",
            length=170,
            showvalue=False,
            bg="#FFFFFF",
            troughcolor="#DCE4F2",
            highlightthickness=0,
            command=_on_slide,
        )
        slider.set(int(self._volume * 100))
        slider.pack(pady=(0, 8))

        if has_crowd:
            c_lbl = tk.Label(
                popup,
                text=f"Crowd Noise: {int(self._crowd_volume * 100)}%",
                bg="#FFFFFF",
                fg="#374151",
                font=("Segoe UI", 10, "bold"),
            )
            c_lbl.pack(pady=(2, 2))

            def _on_crowd_slide(val) -> None:
                self._crowd_volume = float(val) / 100.0
                c_lbl.config(text=f"Crowd Noise: {int(self._crowd_volume * 100)}%")
                if self._on_crowd_volume_change:
                    self._on_crowd_volume_change(self._crowd_volume)

            c_slider = tk.Scale(
                popup,
                from_=0,
                to=100,
                orient="horizontal",
                length=170,
                showvalue=False,
                bg="#FFFFFF",
                troughcolor="#FDE68A",
                highlightthickness=0,
                command=_on_crowd_slide,
            )
            c_slider.set(int(self._crowd_volume * 100))
            c_slider.pack(pady=(0, 8))

        popup.bind("<FocusOut>", lambda _e: popup.destroy())
        popup.focus_set()


class ETSTimerBox(tk.Frame):
    """Exact ETS-style rectangular black-header / white-body timer box (00 : 00 : 34)."""

    def __init__(self, master) -> None:
        super().__init__(
            master,
            bg=ETS_BLACK,
            bd=1,
            relief="solid",
            highlightbackground=ETS_BLACK,
            highlightthickness=1,
        )
        self.header_lbl = tk.Label(
            self,
            text="PREPARATION TIME",
            bg=ETS_BLACK,
            fg="#FFFFFF",
            font=("Segoe UI", 11, "bold"),
            width=22,
            pady=8,
        )
        self.header_lbl.pack(fill="x")

        self.time_lbl = tk.Label(
            self,
            text="00 : 00 : 00",
            bg=ETS_WHITE_BG,
            fg="#111111",
            font=("Segoe UI", 18, "normal"),
            width=15,
            pady=10,
        )
        self.time_lbl.pack(fill="x")

    def update_timer(self, label: str, seconds: float) -> None:
        self.header_lbl.config(text=label.upper() if label else "TIME")
        sec_int = max(0, int(seconds + 0.999)) if seconds > 0 else 0
        hours = sec_int // 3600
        minutes = (sec_int % 3600) // 60
        secs = sec_int % 60
        self.time_lbl.config(text=f"{hours:02d} : {minutes:02d} : {secs:02d}")
