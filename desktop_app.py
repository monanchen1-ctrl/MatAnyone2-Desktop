import ctypes
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import traceback
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, ttk

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageTk

# Enable High-DPI crisp rendering on Windows
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass

ROOT = os.path.dirname(os.path.abspath(__file__))
BUNDLE_ROOT = os.path.abspath(os.path.join(ROOT, "..")) if os.path.basename(ROOT).lower() == "app" else ROOT
os.chdir(ROOT)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "hugging_face"))

# Configure bundled offline Torch Hub cache (ResNet50 / ResNet18) before importing torch
_LOCAL_TORCH_CACHE = os.path.join(ROOT, "pretrained_models", "torch_cache")
if os.path.isdir(_LOCAL_TORCH_CACHE):
    os.environ.setdefault("TORCH_HOME", _LOCAL_TORCH_CACHE)


def find_ffmpeg_exe() -> str:
    py_dir = os.path.dirname(os.path.abspath(sys.executable))
    candidates = [
        os.path.join(py_dir, "Scripts", "ffmpeg.exe"),
        os.path.join(py_dir, "ffmpeg.exe"),
        os.path.join(BUNDLE_ROOT, "runtime", "Scripts", "ffmpeg.exe"),
        os.path.join(ROOT, ".venv", "Scripts", "ffmpeg.exe"),
    ]
    for c in candidates:
        if os.path.isfile(c):
            return c
    try:
        import imageio_ffmpeg

        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and os.path.isfile(exe):
            return exe
    except Exception:
        pass
    found = shutil.which("ffmpeg")
    return found or ""


FFMPEG_EXE = find_ffmpeg_exe()
if FFMPEG_EXE:
    _ff_dir = os.path.dirname(FFMPEG_EXE)
    os.environ["PATH"] = _ff_dir + os.pathsep + os.environ.get("PATH", "")
    os.environ.setdefault("IMAGEIO_FFMPEG_EXE", FFMPEG_EXE)

LOG_FILE = os.path.join(BUNDLE_ROOT, "desktop_app.log")
SETTINGS_FILE = os.path.join(BUNDLE_ROOT, "ui_settings.json")
DEFAULT_RESULTS_DIR = os.path.join(BUNDLE_ROOT, "results")
os.makedirs(DEFAULT_RESULTS_DIR, exist_ok=True)

# Under pythonw.exe on Windows, sys.stdout / sys.stderr are None, which breaks libraries calling .write()/.flush()
if sys.stdout is None or sys.stderr is None:
    _log_stream = open(LOG_FILE, "a", encoding="utf-8", buffering=1)
    if sys.stdout is None:
        sys.stdout = _log_stream
    if sys.stderr is None:
        sys.stderr = _log_stream

VIDEO_EXTS = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}

PRESET_GREEN_PERSON = "绿底 + 正常人像"
PRESET_GREEN_WHITE = "绿底 + 纯白遮罩"
PRESET_BLACK_WHITE = "黑底 + 纯白遮罩"
PRESET_CUSTOM = "自定义颜色组合"

FG_MODE_PERSON = "显示正常人像"
FG_MODE_SOLID = "填充纯色遮罩"


def log_msg(msg: str) -> None:
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}\n"
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line)
    except Exception:
        pass


def hex_to_rgb01(hex_str: str) -> np.ndarray:
    h = hex_str.strip().lstrip("#")
    if len(h) != 6:
        h = "00C803"
    r = int(h[0:2], 16) / 255.0
    g = int(h[2:4], 16) / 255.0
    b = int(h[4:6], 16) / 255.0
    return np.array([r, g, b], dtype=np.float32).reshape((1, 1, 3))


def text_color_for_hex(hex_str: str) -> str:
    h = hex_str.strip().lstrip("#")
    if len(h) != 6:
        return "#FFFFFF"
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    return "#111111" if lum > 150 else "#FFFFFF"


class MatAnyone2DesktopApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("MatAnyone 2 - 智能视频与图像抠像工具 (本地桌面版)")
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        ww = min(1440, int(sw * 0.88))
        wh = min(920, int(sh * 0.88))
        self.root.geometry(f"{ww}x{wh}+{(sw - ww) // 2}+{(sh - wh) // 2}")
        self.root.minsize(1040, 680)
        self.root.configure(bg="#14191F")

        ico_path = os.path.join(ROOT, "assets", "matanyone2_app.ico")
        if os.path.exists(ico_path):
            try:
                self.root.iconbitmap(ico_path)
            except Exception:
                pass

        # Load persisted UI preferences
        self.settings = self._load_settings()
        self.save_dir: str = self.settings.get("save_dir", DEFAULT_RESULTS_DIR)
        if not self.save_dir or not os.path.isdir(self.save_dir):
            self.save_dir = DEFAULT_RESULTS_DIR

        # Runtime / model state
        self.device_str = "cpu"
        self.sam_controller = None
        self.mat_model = None
        self.models_ready = False
        self.is_busy = False
        self.cancel_flag = False

        # Media state
        self.input_path: str = ""
        self.is_video: bool = False
        self.video_fps: float = 25.0
        self.total_frames: int = 0
        self.start_frame_idx: int = 0
        self.current_frame_rgb: np.ndarray | None = None  # HxWx3 uint8

        # Interactive SAM prompt state
        self.click_points: list[list[int]] = []
        self.click_labels: list[int] = []
        self.current_mask: np.ndarray | None = None
        self.locked_masks: list[np.ndarray] = []
        self.external_mask_mode: bool = False
        self.sam_embedded_idx: int = -1

        # Color & Output Mode state
        self.bg_hex: str = self.settings.get("bg_hex", "#00C803")
        self.fg_hex: str = self.settings.get("fg_hex", "#FFFFFF")
        self._updating_preset = False

        # Canvas coordinate transform state
        self.display_photo: ImageTk.PhotoImage | None = None
        self.canvas_img_offset = (0, 0)
        self.canvas_img_scale = 1.0
        self.preview_rgb: np.ndarray | None = None

        # Output file from latest run
        self.last_out_path: str = ""

        self._setup_styles()
        self._build_ui()

        # Apply saved preset / custom colors to UI widgets
        saved_preset = self.settings.get("preset", PRESET_GREEN_PERSON)
        saved_fg_mode = self.settings.get("fg_mode", FG_MODE_PERSON)
        self.preset_var.set(saved_preset)
        self.fg_mode_var.set(saved_fg_mode)
        if saved_preset != PRESET_CUSTOM:
            self._on_preset_changed()
        else:
            self._refresh_color_widgets()

        # Start loading GPU & SAM in background immediately
        threading.Thread(target=self._init_backend, daemon=True).start()

    # ---------------- Settings Persistence ----------------
    def _load_settings(self) -> dict:
        if os.path.exists(SETTINGS_FILE):
            try:
                with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def _save_settings(self) -> None:
        data = {
            "save_dir": self.save_dir,
            "preset": self.preset_var.get(),
            "bg_hex": self.bg_hex,
            "fg_mode": self.fg_mode_var.get(),
            "fg_hex": self.fg_hex,
        }
        try:
            with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    # ---------------- UI Construction ----------------
    def _setup_styles(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure("TFrame", background="#14191F")
        style.configure("Panel.TFrame", background="#1D242D")
        style.configure("TLabel", background="#1D242D", foreground="#E6EDF3", font=("Microsoft YaHei UI", 10))
        style.configure("Header.TLabel", background="#14191F", foreground="#FFFFFF", font=("Microsoft YaHei UI", 14, "bold"))
        style.configure("Sub.TLabel", background="#14191F", foreground="#8B949E", font=("Microsoft YaHei UI", 9))
        style.configure("Section.TLabel", background="#1D242D", foreground="#2DC464", font=("Microsoft YaHei UI", 10, "bold"))
        style.configure(
            "Green.Horizontal.TProgressbar",
            troughcolor="#0D1117",
            background="#2DC464",
            bordercolor="#1D242D",
            lightcolor="#2DC464",
            darkcolor="#2DC464",
        )

    def _build_ui(self) -> None:
        # Top Header
        header = ttk.Frame(self.root)
        header.pack(fill=tk.X, padx=16, pady=(10, 4))

        title_box = ttk.Frame(header)
        title_box.pack(side=tk.LEFT)
        ttk.Label(title_box, text="MatAnyone 2 智能视频/图像抠像", style="Header.TLabel").pack(anchor=tk.W)
        ttk.Label(
            title_box,
            text="离线本地桌面版 | 左键点选保留人物，右键点选排除背景 | 支持自定义背景色、遮罩色与保存目录",
            style="Sub.TLabel",
        ).pack(anchor=tk.W, pady=(2, 0))

        self.gpu_badge = tk.Label(
            header,
            text="⏳ 正在初始化 GPU...",
            bg="#26303D",
            fg="#F0B72F",
            font=("Microsoft YaHei UI", 9, "bold"),
            padx=10,
            pady=5,
        )
        self.gpu_badge.pack(side=tk.RIGHT, pady=2)

        # Main Split Body
        body = ttk.Frame(self.root)
        body.pack(fill=tk.BOTH, expand=True, padx=16, pady=6)

        # Left Control Sidebar (Fixed Bottom Action Bar + Scrollable Settings Above)
        sidebar_outer = tk.Frame(body, bg="#1D242D", width=360)
        sidebar_outer.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 12))
        sidebar_outer.pack_propagate(False)

        # Pinned Bottom Action Bar (Always visible regardless of DPI/window height!)
        action_bar = tk.Frame(sidebar_outer, bg="#181F27", highlightthickness=1, highlightbackground="#30363D")
        action_bar.pack(side=tk.BOTTOM, fill=tk.X, padx=8, pady=8)

        self.run_btn = self._make_btn(
            action_bar, "▶ 开始智能抠像", self._start_matting, bg="#238636", active_bg="#2EA043", bold=True
        )
        self.run_btn.pack(fill=tk.X, padx=8, pady=(8, 4))

        row_act = tk.Frame(action_bar, bg="#181F27")
        row_act.pack(fill=tk.X, padx=8, pady=(0, 8))
        self.stop_btn = self._make_btn(row_act, "⏹ 取消", self._cancel_matting, bg="#6E2C2C", active_bg="#8B3838")
        self.stop_btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 3))
        self._make_btn(row_act, "📂 打开保存目录", self._open_results_dir).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=3
        )
        self._make_btn(row_act, "▶ 播放结果", self._open_last_out).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=(3, 0)
        )

        # Scrollable Settings Area Above Action Bar
        scroll_wrap = tk.Frame(sidebar_outer, bg="#1D242D")
        scroll_wrap.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        self.sb_canvas = tk.Canvas(scroll_wrap, bg="#1D242D", highlightthickness=0, width=342)
        sb_scrollbar = ttk.Scrollbar(scroll_wrap, orient=tk.VERTICAL, command=self.sb_canvas.yview)
        self.sb_inner = tk.Frame(self.sb_canvas, bg="#1D242D")

        self.sb_inner.bind(
            "<Configure>", lambda _e: self.sb_canvas.configure(scrollregion=self.sb_canvas.bbox("all"))
        )
        self._sb_win_id = self.sb_canvas.create_window((0, 0), window=self.sb_inner, anchor="nw")
        self.sb_canvas.bind(
            "<Configure>", lambda e: self.sb_canvas.itemconfigure(self._sb_win_id, width=e.width)
        )
        self.sb_canvas.configure(yscrollcommand=sb_scrollbar.set)

        self.sb_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Bind mousewheel when hovering over sidebar
        def _on_mousewheel(event):
            self.sb_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        sidebar_outer.bind("<Enter>", lambda _e: self.root.bind_all("<MouseWheel>", _on_mousewheel))
        sidebar_outer.bind("<Leave>", lambda _e: self.root.unbind_all("<MouseWheel>"))

        self._build_sidebar_controls(self.sb_inner)

        # Right Interactive Canvas Area
        right_pane = ttk.Frame(body, style="Panel.TFrame")
        right_pane.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        top_bar = tk.Frame(right_pane, bg="#1D242D")
        top_bar.pack(fill=tk.X, padx=12, pady=(8, 4))

        self.media_info_var = tk.StringVar(value="尚未加载素材 — 请点击左侧「选择视频或图片」或「加载测试视频」")
        tk.Label(
            top_bar,
            textvariable=self.media_info_var,
            bg="#1D242D",
            fg="#C9D1D9",
            font=("Microsoft YaHei UI", 9),
            anchor="w",
        ).pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Start-frame selector bar
        self.frame_bar = tk.Frame(right_pane, bg="#1D242D")
        self.frame_bar.pack(fill=tk.X, padx=12, pady=(0, 6))
        tk.Label(self.frame_bar, text="起始帧:", bg="#1D242D", fg="#8B949E", font=("Microsoft YaHei UI", 9)).pack(side=tk.LEFT)
        self.frame_slider = tk.Scale(
            self.frame_bar,
            from_=1,
            to=1,
            orient=tk.HORIZONTAL,
            bg="#1D242D",
            fg="#E6EDF3",
            highlightthickness=0,
            troughcolor="#0D1117",
            activebackground="#2DC464",
        )
        self.frame_slider.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=8)
        self.frame_slider.bind("<ButtonRelease-1>", self._on_frame_slider_release)

        # Canvas
        self.canvas = tk.Canvas(
            right_pane, bg="#0D1117", highlightthickness=1, highlightbackground="#30363D", cursor="crosshair"
        )
        self.canvas.pack(fill=tk.BOTH, expand=True, padx=12, pady=(0, 10))
        self.canvas.bind("<Configure>", lambda _e: self._redraw_canvas())
        self.canvas.bind("<Button-1>", lambda e: self._on_canvas_click(e, label=1))
        self.canvas.bind("<Button-3>", lambda e: self._on_canvas_click(e, label=0))
        self.canvas.bind("<B3-Motion>", self._on_canvas_right_drag)

        # Bottom Progress Bar
        bottom = tk.Frame(self.root, bg="#1D242D")
        bottom.pack(fill=tk.X, padx=16, pady=(0, 12))

        self.status_var = tk.StringVar(value="正在加载分割模型，请稍候...")
        tk.Label(
            bottom,
            textvariable=self.status_var,
            bg="#1D242D",
            fg="#E6EDF3",
            font=("Microsoft YaHei UI", 9),
            anchor="w",
        ).pack(fill=tk.X, padx=12, pady=(6, 4))

        self.progress_var = tk.DoubleVar(value=0.0)
        self.progressbar = ttk.Progressbar(
            bottom,
            variable=self.progress_var,
            maximum=100.0,
            style="Green.Horizontal.TProgressbar",
        )
        self.progressbar.pack(fill=tk.X, padx=12, pady=(0, 8))

    def _make_btn(self, parent, text, command, bg="#26303D", fg="#FFFFFF", active_bg="#344254", bold=False, padx=8, pady=5):
        font = ("Microsoft YaHei UI", 10, "bold") if bold else ("Microsoft YaHei UI", 9)
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg=bg,
            fg=fg,
            activebackground=active_bg,
            activeforeground=fg,
            relief=tk.FLAT,
            bd=0,
            padx=padx,
            pady=pady,
            cursor="hand2",
            font=font,
        )

    def _build_sidebar_controls(self, sb: tk.Frame) -> None:
        pad = {"padx": 12}

        # ===== Section 1: Media Import =====
        ttk.Label(sb, text="① 导入素材", style="Section.TLabel").pack(anchor=tk.W, pady=(10, 4), **pad)
        row_imp = tk.Frame(sb, bg="#1D242D")
        row_imp.pack(fill=tk.X, pady=2, **pad)
        self._make_btn(
            row_imp, "📂 选择视频或图片...", self._choose_media, bg="#2F81F7", active_bg="#388BFD", bold=True
        ).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 4))
        self._make_btn(row_imp, "🎬 测试示例", self._load_demo_sample).pack(side=tk.RIGHT)

        tk.Frame(sb, bg="#30363D", height=1).pack(fill=tk.X, padx=12, pady=7)

        # ===== Section 2: SAM Masking =====
        ttk.Label(sb, text="② 点击画面框选目标 (SAM)", style="Section.TLabel").pack(anchor=tk.W, pady=(0, 3), **pad)
        tk.Label(
            sb,
            text="• 左键点击人物 = 保留目标  |  右键点击 = 排除背景",
            bg="#1D242D",
            fg="#8B949E",
            font=("Microsoft YaHei UI", 8),
        ).pack(anchor=tk.W, pady=(0, 4), **pad)

        row_mask = tk.Frame(sb, bg="#1D242D")
        row_mask.pack(fill=tk.X, pady=2, **pad)
        self._make_btn(row_mask, "➕ 锁定多目标", self._lock_current_mask).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 4)
        )
        self._make_btn(row_mask, "🗑️ 重置选点", self._clear_masks).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=(4, 0)
        )

        self._make_btn(sb, "📁 导入现成遮罩图 (支持绿幕/黑白/透明)", self._import_external_mask).pack(
            fill=tk.X, pady=2, **pad
        )

        tk.Frame(sb, bg="#30363D", height=1).pack(fill=tk.X, padx=12, pady=7)

        # ===== Section 3: Color & Output Mode Module =====
        ttk.Label(sb, text="③ 颜色与输出模式", style="Section.TLabel").pack(anchor=tk.W, pady=(0, 4), **pad)

        p_row = tk.Frame(sb, bg="#1D242D")
        p_row.pack(fill=tk.X, pady=3, **pad)
        tk.Label(p_row, text="快捷模式:", bg="#1D242D", fg="#C9D1D9", font=("Microsoft YaHei UI", 9)).pack(side=tk.LEFT)
        self.preset_var = tk.StringVar(value=PRESET_GREEN_PERSON)
        self.preset_combo = ttk.Combobox(
            p_row,
            textvariable=self.preset_var,
            values=[PRESET_GREEN_PERSON, PRESET_GREEN_WHITE, PRESET_BLACK_WHITE, PRESET_CUSTOM],
            state="readonly",
            width=19,
        )
        self.preset_combo.pack(side=tk.RIGHT)
        self.preset_combo.bind("<<ComboboxSelected>>", lambda _e: self._on_preset_changed())

        # Background Color Picker Row
        bg_row = tk.Frame(sb, bg="#1D242D")
        bg_row.pack(fill=tk.X, pady=3, **pad)
        tk.Label(bg_row, text="背景颜色:", bg="#1D242D", fg="#C9D1D9", font=("Microsoft YaHei UI", 9)).pack(side=tk.LEFT)

        bg_right = tk.Frame(bg_row, bg="#1D242D")
        bg_right.pack(side=tk.RIGHT)
        for quick_lbl, quick_hex in [("绿", "#00C803"), ("黑", "#000000"), ("白", "#FFFFFF")]:
            tk.Button(
                bg_right,
                text=quick_lbl,
                command=lambda hx=quick_hex: self._set_bg_color(hx, mark_custom=True),
                bg=quick_hex,
                fg=text_color_for_hex(quick_hex),
                relief=tk.SOLID,
                bd=1,
                padx=5,
                pady=1,
                cursor="hand2",
                font=("Microsoft YaHei UI", 8),
            ).pack(side=tk.LEFT, padx=2)

        self.bg_swatch_btn = tk.Button(
            bg_right,
            text=f" {self.bg_hex} 选色 ",
            command=self._pick_bg_color_dialog,
            bg=self.bg_hex,
            fg=text_color_for_hex(self.bg_hex),
            relief=tk.SOLID,
            bd=1,
            padx=6,
            pady=2,
            cursor="hand2",
            font=("Consolas", 9, "bold"),
        )
        self.bg_swatch_btn.pack(side=tk.LEFT, padx=(4, 0))

        # Foreground / Mask Position Mode Row
        fg_mode_row = tk.Frame(sb, bg="#1D242D")
        fg_mode_row.pack(fill=tk.X, pady=3, **pad)
        tk.Label(fg_mode_row, text="遮罩位置:", bg="#1D242D", fg="#C9D1D9", font=("Microsoft YaHei UI", 9)).pack(side=tk.LEFT)
        self.fg_mode_var = tk.StringVar(value=FG_MODE_PERSON)
        self.fg_mode_combo = ttk.Combobox(
            fg_mode_row,
            textvariable=self.fg_mode_var,
            values=[FG_MODE_PERSON, FG_MODE_SOLID],
            state="readonly",
            width=19,
        )
        self.fg_mode_combo.pack(side=tk.RIGHT)
        self.fg_mode_combo.bind("<<ComboboxSelected>>", lambda _e: self._on_fg_mode_manual_change())

        # Foreground Solid Color Row (enabled when FG_MODE_SOLID is chosen)
        self.fg_color_row = tk.Frame(sb, bg="#1D242D")
        self.fg_color_row.pack(fill=tk.X, pady=2, **pad)
        self.fg_color_lbl = tk.Label(
            self.fg_color_row, text="遮罩颜色:", bg="#1D242D", fg="#C9D1D9", font=("Microsoft YaHei UI", 9)
        )
        self.fg_color_lbl.pack(side=tk.LEFT)

        fg_right = tk.Frame(self.fg_color_row, bg="#1D242D")
        fg_right.pack(side=tk.RIGHT)
        for quick_lbl, quick_hex in [("白", "#FFFFFF"), ("黑", "#000000"), ("绿", "#00C803")]:
            tk.Button(
                fg_right,
                text=quick_lbl,
                command=lambda hx=quick_hex: self._set_fg_color(hx, mark_custom=True),
                bg=quick_hex,
                fg=text_color_for_hex(quick_hex),
                relief=tk.SOLID,
                bd=1,
                padx=5,
                pady=1,
                cursor="hand2",
                font=("Microsoft YaHei UI", 8),
            ).pack(side=tk.LEFT, padx=2)

        self.fg_swatch_btn = tk.Button(
            fg_right,
            text=f" {self.fg_hex} 选色 ",
            command=self._pick_fg_color_dialog,
            bg=self.fg_hex,
            fg=text_color_for_hex(self.fg_hex),
            relief=tk.SOLID,
            bd=1,
            padx=6,
            pady=2,
            cursor="hand2",
            font=("Consolas", 9, "bold"),
        )
        self.fg_swatch_btn.pack(side=tk.LEFT, padx=(4, 0))

        self.mode_summary_var = tk.StringVar(value="")
        tk.Label(
            sb,
            textvariable=self.mode_summary_var,
            bg="#14191F",
            fg="#7EE787",
            font=("Microsoft YaHei UI", 8),
            padx=8,
            pady=4,
            anchor="w",
        ).pack(fill=tk.X, pady=(4, 2), **pad)

        tk.Frame(sb, bg="#30363D", height=1).pack(fill=tk.X, padx=12, pady=7)

        # ===== Section 4: Save Location & Detail Params =====
        ttk.Label(sb, text="④ 保存位置与边缘参数", style="Section.TLabel").pack(anchor=tk.W, pady=(0, 4), **pad)

        tk.Label(sb, text="视频/图片保存文件夹:", bg="#1D242D", fg="#C9D1D9", font=("Microsoft YaHei UI", 9)).pack(
            anchor=tk.W, **pad
        )
        save_row = tk.Frame(sb, bg="#1D242D")
        save_row.pack(fill=tk.X, pady=(2, 6), **pad)
        self.save_dir_var = tk.StringVar(value=self.save_dir)
        save_entry = tk.Entry(
            save_row,
            textvariable=self.save_dir_var,
            state="readonly",
            readonlybackground="#0D1117",
            fg="#C9D1D9",
            relief=tk.FLAT,
            font=("Microsoft YaHei UI", 8),
        )
        save_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=4, padx=(0, 6))
        self._make_btn(save_row, "📁 选择位置...", self._choose_save_dir, bg="#30363D", active_bg="#484F58", pady=3).pack(
            side=tk.RIGHT
        )

        er_row = tk.Frame(sb, bg="#1D242D")
        er_row.pack(fill=tk.X, pady=2, **pad)
        tk.Label(er_row, text="边缘腐蚀 (Erode):", bg="#1D242D", fg="#C9D1D9", font=("Microsoft YaHei UI", 9)).pack(side=tk.LEFT)
        self.erode_var = tk.IntVar(value=10)
        tk.Spinbox(
            er_row, from_=0, to=30, textvariable=self.erode_var, width=6, bg="#0D1117", fg="#FFFFFF", insertbackground="#FFFFFF"
        ).pack(side=tk.RIGHT)

        di_row = tk.Frame(sb, bg="#1D242D")
        di_row.pack(fill=tk.X, pady=2, **pad)
        tk.Label(di_row, text="边缘膨胀 (Dilate):", bg="#1D242D", fg="#C9D1D9", font=("Microsoft YaHei UI", 9)).pack(side=tk.LEFT)
        self.dilate_var = tk.IntVar(value=10)
        tk.Spinbox(
            di_row, from_=0, to=30, textvariable=self.dilate_var, width=6, bg="#0D1117", fg="#FFFFFF", insertbackground="#FFFFFF"
        ).pack(side=tk.RIGHT)

        res_row = tk.Frame(sb, bg="#1D242D")
        res_row.pack(fill=tk.X, pady=(3, 10), **pad)
        tk.Label(res_row, text="最大短边分辨率:", bg="#1D242D", fg="#C9D1D9", font=("Microsoft YaHei UI", 9)).pack(side=tk.LEFT)
        self.max_size_var = tk.StringVar(value="1080p (推荐)")
        ttk.Combobox(
            res_row,
            textvariable=self.max_size_var,
            values=["原始分辨率", "1080p (推荐)", "720p (极速)"],
            state="readonly",
            width=16,
        ).pack(side=tk.RIGHT)

    # ---------------- Color & Save Path Callbacks ----------------
    def _on_preset_changed(self) -> None:
        if self._updating_preset:
            return
        self._updating_preset = True
        try:
            preset = self.preset_var.get()
            if preset == PRESET_GREEN_PERSON:
                self.bg_hex = "#00C803"
                self.fg_mode_var.set(FG_MODE_PERSON)
            elif preset == PRESET_GREEN_WHITE:
                self.bg_hex = "#00C803"
                self.fg_mode_var.set(FG_MODE_SOLID)
                self.fg_hex = "#FFFFFF"
            elif preset == PRESET_BLACK_WHITE:
                self.bg_hex = "#000000"
                self.fg_mode_var.set(FG_MODE_SOLID)
                self.fg_hex = "#FFFFFF"
            self._refresh_color_widgets()
            self._save_settings()
        finally:
            self._updating_preset = False

    def _sync_preset_label_from_values(self) -> None:
        bg = self.bg_hex.upper()
        fg = self.fg_hex.upper()
        fmode = self.fg_mode_var.get()
        if fmode == FG_MODE_PERSON and bg == "#00C803":
            self.preset_var.set(PRESET_GREEN_PERSON)
        elif fmode == FG_MODE_SOLID and bg == "#00C803" and fg == "#FFFFFF":
            self.preset_var.set(PRESET_GREEN_WHITE)
        elif fmode == FG_MODE_SOLID and bg == "#000000" and fg == "#FFFFFF":
            self.preset_var.set(PRESET_BLACK_WHITE)
        else:
            self.preset_var.set(PRESET_CUSTOM)

    def _on_fg_mode_manual_change(self) -> None:
        if self.fg_mode_var.get() == FG_MODE_SOLID and not self.fg_hex:
            self.fg_hex = "#FFFFFF"
        self._sync_preset_label_from_values()
        self._refresh_color_widgets()
        self._save_settings()

    def _set_bg_color(self, hex_code: str, mark_custom: bool = False) -> None:
        self.bg_hex = hex_code.upper()
        if mark_custom:
            self._sync_preset_label_from_values()
        self._refresh_color_widgets()
        self._save_settings()

    def _set_fg_color(self, hex_code: str, mark_custom: bool = False) -> None:
        self.fg_hex = hex_code.upper()
        self.fg_mode_var.set(FG_MODE_SOLID)
        if mark_custom:
            self._sync_preset_label_from_values()
        self._refresh_color_widgets()
        self._save_settings()

    def _pick_bg_color_dialog(self) -> None:
        _, hx = colorchooser.askcolor(color=self.bg_hex, title="选择背景颜色", parent=self.root)
        if hx:
            self._set_bg_color(hx, mark_custom=True)

    def _pick_fg_color_dialog(self) -> None:
        _, hx = colorchooser.askcolor(color=self.fg_hex, title="选择遮罩区域填充颜色", parent=self.root)
        if hx:
            self._set_fg_color(hx, mark_custom=True)

    def _refresh_color_widgets(self) -> None:
        self.bg_swatch_btn.configure(
            text=f" {self.bg_hex.upper()} 选色 ",
            bg=self.bg_hex,
            fg=text_color_for_hex(self.bg_hex),
            activebackground=self.bg_hex,
            activeforeground=text_color_for_hex(self.bg_hex),
        )
        self.fg_swatch_btn.configure(
            text=f" {self.fg_hex.upper()} 选色 ",
            bg=self.fg_hex,
            fg=text_color_for_hex(self.fg_hex),
            activebackground=self.fg_hex,
            activeforeground=text_color_for_hex(self.fg_hex),
        )
        is_solid = self.fg_mode_var.get() == FG_MODE_SOLID
        if is_solid:
            self.fg_color_lbl.configure(fg="#C9D1D9")
            self.fg_swatch_btn.configure(state=tk.NORMAL)
            summary = f"当前输出: 背景 [{self.bg_hex.upper()}]  +  遮罩位置 [纯色 {self.fg_hex.upper()}]"
        else:
            self.fg_color_lbl.configure(fg="#6E7681")
            self.fg_swatch_btn.configure(state=tk.DISABLED)
            summary = f"当前输出: 背景 [{self.bg_hex.upper()}]  +  遮罩位置 [保留原片正常人像]"
        self.mode_summary_var.set(summary)

    def _choose_save_dir(self) -> None:
        chosen = filedialog.askdirectory(
            initialdir=self.save_dir if os.path.isdir(self.save_dir) else ROOT,
            title="选择抠像视频/图片的保存文件夹",
            parent=self.root,
        )
        if chosen:
            os.makedirs(chosen, exist_ok=True)
            self.save_dir = os.path.normpath(chosen)
            self.save_dir_var.set(self.save_dir)
            self._save_settings()
            self.status_var.set(f"📁 已将保存目录更改为: {self.save_dir}")

    # ---------------- Backend Initialization ----------------
    def _init_backend(self) -> None:
        try:
            import torch
            from tools.interact_tools import SamControler

            self.device_str = "cuda" if torch.cuda.is_available() else "cpu"
            gpu_name = torch.cuda.get_device_name(0) if self.device_str == "cuda" else "CPU"
            sam_ckpt = os.path.join(ROOT, "pretrained_models", "sam_vit_b_01ec64.pth")
            if not os.path.exists(sam_ckpt):
                raise FileNotFoundError(f"未找到分割模型权重: {sam_ckpt}")

            self.sam_controller = SamControler(sam_ckpt, "vit_b", self.device_str)
            self.models_ready = True

            def _on_ready():
                self.gpu_badge.configure(text=f"🟢 {gpu_name}", bg="#163826", fg="#2DC464")
                self.status_var.set("模型就绪！请导入视频或图片，然后在右侧画面上左键点击要抠出的人物。")
                if self.current_frame_rgb is not None:
                    self._ensure_sam_embedded()

            self.root.after(0, _on_ready)
        except Exception as e:
            log_msg("Init error:\n" + traceback.format_exc())
            err_text = str(e)
            self.root.after(
                0,
                lambda: (
                    self.gpu_badge.configure(text="🔴 初始化失败", bg="#3D1F24", fg="#FF7B72"),
                    self.status_var.set(f"初始化失败: {err_text}"),
                    messagebox.showerror("模型加载失败", f"初始化模型出错:\n{err_text}"),
                ),
            )

    def _get_or_load_matanyone2(self):
        if self.mat_model is not None:
            return self.mat_model
        from hydra.core.global_hydra import GlobalHydra
        from matanyone2.utils.get_default_model import get_matanyone2_model

        ckpt_path = os.path.join(ROOT, "pretrained_models", "matanyone2.pth")
        if not os.path.exists(ckpt_path):
            raise FileNotFoundError(f"未找到 MatAnyone2 权重: {ckpt_path}")
        try:
            GlobalHydra.instance().clear()
        except Exception:
            pass
        self.mat_model = get_matanyone2_model(ckpt_path, self.device_str).to(self.device_str).eval()
        return self.mat_model

    # ---------------- Media Loading ----------------
    def _choose_media(self) -> None:
        if self.is_busy:
            return
        path = filedialog.askopenfilename(
            title="选择视频或图片",
            filetypes=[
                ("视频与图片文件", "*.mp4 *.mov *.avi *.mkv *.webm *.png *.jpg *.jpeg *.webp *.bmp"),
                ("视频文件", "*.mp4 *.mov *.avi *.mkv *.webm"),
                ("图片文件", "*.png *.jpg *.jpeg *.webp *.bmp"),
                ("所有文件", "*.*"),
            ],
        )
        if path:
            self._load_media(path)

    def _load_demo_sample(self) -> None:
        if self.is_busy:
            return
        video_dir = os.path.join(ROOT, "inputs", "video")
        if os.path.isdir(video_dir):
            for name in sorted(os.listdir(video_dir)):
                candidate = os.path.join(video_dir, name)
                if os.path.isfile(candidate) and os.path.splitext(name)[1].lower() in VIDEO_EXTS:
                    self._load_media(candidate)
                    return
        messagebox.showinfo(
            "提示",
            "开源版本未内置测试视频素材。\n\n"
            "你可以直接点击「导入视频 / 图片」选择本机文件，\n"
            f"或将常用测试视频放到：\n{video_dir}",
        )

    def _read_video_frame_at(self, path: str, frame_idx: int) -> np.ndarray | None:
        cap = cv2.VideoCapture(path)
        if frame_idx > 0:
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
        ret, frame = cap.read()
        cap.release()
        if not ret or frame is None:
            return None
        return cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

    def _load_media(self, path: str) -> None:
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext in VIDEO_EXTS:
                cap = cv2.VideoCapture(path)
                if not cap.isOpened():
                    raise RuntimeError("无法解码该视频文件")
                fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
                total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
                ret, frame = cap.read()
                cap.release()
                if not ret or frame is None:
                    raise RuntimeError("读取视频首帧失败")
                frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                self.is_video = True
                self.video_fps = fps
                self.total_frames = max(1, total)
                self.frame_slider.configure(from_=1, to=self.total_frames, state=tk.NORMAL)
                self.frame_slider.set(1)
            elif ext in IMAGE_EXTS:
                img = Image.open(path).convert("RGB")
                frame_rgb = np.array(img)
                self.is_video = False
                self.video_fps = 0.0
                self.total_frames = 1
                self.frame_slider.configure(from_=1, to=1, state=tk.DISABLED)
                self.frame_slider.set(1)
            else:
                messagebox.showwarning("不支持的格式", f"暂不支持的文件后缀: {ext}")
                return

            self.input_path = path
            self.start_frame_idx = 0
            self.current_frame_rgb = frame_rgb
            self.sam_embedded_idx = -1
            self._clear_masks(silent=True)

            h, w = frame_rgb.shape[:2]
            kind = f"视频 ({self.total_frames} 帧, {self.video_fps:.1f} FPS)" if self.is_video else "单张图片"
            self.media_info_var.set(f"当前素材: {os.path.basename(path)}  |  {kind}  |  分辨率: {w}×{h}")
            self.status_var.set("素材已加载！请在画面目标人物上【左键点击】生成遮罩（右键点击可排除多余区域）。")

            if self.models_ready:
                self._ensure_sam_embedded()
            self._update_preview_overlay()
        except Exception as e:
            messagebox.showerror("加载失败", f"无法打开文件:\n{e}")

    def _on_frame_slider_release(self, _event) -> None:
        if not self.is_video or self.is_busy or not self.input_path:
            return
        idx = max(0, int(self.frame_slider.get()) - 1)
        if idx == self.start_frame_idx:
            return
        frame_rgb = self._read_video_frame_at(self.input_path, idx)
        if frame_rgb is not None:
            self.start_frame_idx = idx
            self.current_frame_rgb = frame_rgb
            self.sam_embedded_idx = -1
            self._clear_masks(silent=True)
            if self.models_ready:
                self._ensure_sam_embedded()
            self._update_preview_overlay()
            self.status_var.set(f"已切换起始帧至第 {idx + 1} 帧，请点击目标人物添加遮罩。")

    # ---------------- SAM Interactive Segmentation ----------------
    def _ensure_sam_embedded(self) -> None:
        if not self.models_ready or self.current_frame_rgb is None:
            return
        if self.sam_embedded_idx == self.start_frame_idx:
            return
        self.sam_controller.sam_controler.reset_image()
        self.sam_controller.sam_controler.set_image(self.current_frame_rgb)
        self.sam_embedded_idx = self.start_frame_idx

    def _canvas_to_image_xy(self, cx: int, cy: int) -> tuple[int, int] | None:
        if self.current_frame_rgb is None or self.canvas_img_scale <= 0:
            return None
        ox, oy = self.canvas_img_offset
        img_x = int(round((cx - ox) / self.canvas_img_scale))
        img_y = int(round((cy - oy) / self.canvas_img_scale))
        h, w = self.current_frame_rgb.shape[:2]
        if img_x < 0 or img_x >= w or img_y < 0 or img_y >= h:
            return None
        return img_x, img_y

    def _erase_at_image_xy(self, img_x: int, img_y: int) -> None:
        if self.current_mask is None:
            return
        h, w = self.current_mask.shape[:2]
        radius = max(12, int(min(h, w) * 0.035))
        cv2.circle(self.current_mask, (img_x, img_y), radius, 0, -1)
        self._update_preview_overlay()
        self.status_var.set("已擦除遮罩局部区域（按住鼠标右键拖动可继续涂抹擦除），确认后点击「▶ 开始智能抠像」。")

    def _on_canvas_right_drag(self, event) -> None:
        if self.is_busy or not self.external_mask_mode or self.current_mask is None:
            return
        xy = self._canvas_to_image_xy(event.x, event.y)
        if xy is not None:
            self._erase_at_image_xy(xy[0], xy[1])

    def _on_canvas_click(self, event, label: int) -> None:
        if self.is_busy or self.current_frame_rgb is None:
            return

        xy = self._canvas_to_image_xy(event.x, event.y)
        if xy is None:
            return
        img_x, img_y = xy

        if self.external_mask_mode and label == 0 and self.current_mask is not None:
            self._erase_at_image_xy(img_x, img_y)
            return

        if not self.models_ready:
            messagebox.showinfo("请稍候", "GPU 分割模型正在完成初始化，请稍等片刻再点击。")
            return

        if self.external_mask_mode:
            self.external_mask_mode = False

        self.click_points.append([int(img_x), int(img_y)])
        self.click_labels.append(int(label))

        try:
            self._ensure_sam_embedded()
            pts = np.array(self.click_points, dtype=np.float32)
            lbls = np.array(self.click_labels, dtype=np.int32)
            prompts = {"point_coords": pts, "point_labels": lbls}
            masks, scores, logits = self.sam_controller.sam_controler.predict(prompts, "point", multimask=True)
            best = int(np.argmax(scores))
            mask, logit = masks[best], logits[best]
            prompts_both = {"point_coords": pts, "point_labels": lbls, "mask_input": logit[None, :, :]}
            masks, scores, _ = self.sam_controller.sam_controler.predict(prompts_both, "both", multimask=True)
            mask = masks[int(np.argmax(scores))]

            self.current_mask = (mask > 0).astype(np.uint8)
            self._update_preview_overlay()
            pos_n = sum(1 for x in self.click_labels if x == 1)
            neg_n = sum(1 for x in self.click_labels if x == 0)
            self.status_var.set(
                f"✅ 已生成人物遮罩（正向点 {pos_n} 个，反向点 {neg_n} 个，已锁定附加目标 {len(self.locked_masks)} 个）。选好颜色后点击「▶ 开始智能抠像」！"
            )
        except Exception as e:
            log_msg("SAM click error:\n" + traceback.format_exc())
            self.status_var.set(f"分割预测出错: {e}")

    def _lock_current_mask(self) -> None:
        if self.is_busy or self.current_mask is None:
            return
        self.locked_masks.append(self.current_mask.copy())
        self.click_points.clear()
        self.click_labels.clear()
        self.current_mask = None
        self.external_mask_mode = False
        self._update_preview_overlay()
        self.status_var.set(f"已锁定第 {len(self.locked_masks)} 个目标！可继续点击画面添加其他人物，或直接开始抠像。")

    def _clear_masks(self, silent: bool = False) -> None:
        if self.is_busy:
            return
        self.click_points.clear()
        self.click_labels.clear()
        self.current_mask = None
        self.locked_masks.clear()
        self.external_mask_mode = False
        self._update_preview_overlay()
        if not silent:
            self.status_var.set("已清空选点与遮罩，请重新在画面上左键点击目标。")

    def _import_external_mask(self) -> None:
        if self.is_busy or self.current_frame_rgb is None:
            messagebox.showinfo("提示", "请先导入视频或图片，再导入对应的遮罩图。")
            return
        mpath = filedialog.askopenfilename(
            title="选择首帧遮罩图片 (支持黑白图 / 绿幕白人图 / 透明PNG)",
            filetypes=[("图片文件", "*.png *.jpg *.jpeg *.bmp *.webp"), ("所有文件", "*.*")],
        )
        if not mpath:
            return
        try:
            from matanyone2.utils.inference_utils import load_smart_mask

            h, w = self.current_frame_rgb.shape[:2]
            mask_255 = load_smart_mask(mpath, target_hw=(h, w))
            self.click_points.clear()
            self.click_labels.clear()
            self.locked_masks.clear()
            self.current_mask = (mask_255 > 127).astype(np.uint8)
            self.external_mask_mode = True
            self._update_preview_overlay()
            self.status_var.set(
                f"✅ 已智能识别外部遮罩: {os.path.basename(mpath)}（提示：右键拖动可擦除多余白块），确认后点击「▶ 开始智能抠像」。"
            )
        except Exception as e:
            messagebox.showerror("导入遮罩失败", str(e))

    def _get_combined_binary_mask(self) -> np.ndarray | None:
        if self.current_frame_rgb is None:
            return None
        h, w = self.current_frame_rgb.shape[:2]
        combined = np.zeros((h, w), dtype=np.uint8)
        for m in self.locked_masks:
            combined = np.maximum(combined, (m > 0).astype(np.uint8))
        if self.current_mask is not None:
            combined = np.maximum(combined, (self.current_mask > 0).astype(np.uint8))
        if combined.max() == 0:
            return None
        return combined * 255

    def _update_preview_overlay(self) -> None:
        if self.current_frame_rgb is None:
            self.preview_rgb = None
            self._redraw_canvas()
            return

        vis = self.current_frame_rgb.copy()
        for m in self.locked_masks:
            region = m > 0
            vis[region] = (vis[region] * 0.45 + np.array([35, 190, 210]) * 0.55).astype(np.uint8)
            contours, _ = cv2.findContours(m.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            cv2.drawContours(vis, contours, -1, (255, 255, 255), 2)

        if self.current_mask is not None:
            region = self.current_mask > 0
            vis[region] = (vis[region] * 0.42 + np.array([45, 210, 100]) * 0.58).astype(np.uint8)
            contours, _ = cv2.findContours(self.current_mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            cv2.drawContours(vis, contours, -1, (255, 255, 255), 2)

        pil_vis = Image.fromarray(vis)
        draw = ImageDraw.Draw(pil_vis)
        r = max(5, int(min(vis.shape[:2]) * 0.008))
        for (px, py), lbl in zip(self.click_points, self.click_labels):
            fill = (45, 220, 95) if lbl == 1 else (245, 65, 65)
            draw.ellipse((px - r, py - r, px + r, py + r), fill=fill, outline=(255, 255, 255), width=2)

        self.preview_rgb = np.array(pil_vis)
        self._redraw_canvas()

    def _redraw_canvas(self) -> None:
        self.canvas.delete("all")
        cw = max(10, self.canvas.winfo_width())
        ch = max(10, self.canvas.winfo_height())

        if self.preview_rgb is None:
            self.canvas.create_text(
                cw // 2,
                ch // 2,
                text="请点击左侧「选择视频或图片」导入素材\n\n加载后：\n• 鼠标左键点击人物 = 选中抠像区域\n• 鼠标右键点击背景 = 剔除多余区域",
                fill="#6E7681",
                font=("Microsoft YaHei UI", 12),
                justify=tk.CENTER,
            )
            return

        ih, iw = self.preview_rgb.shape[:2]
        scale = min((cw - 16) / iw, (ch - 16) / ih)
        nw = max(1, int(iw * scale))
        nh = max(1, int(ih * scale))
        ox = (cw - nw) // 2
        oy = (ch - nh) // 2

        self.canvas_img_offset = (ox, oy)
        self.canvas_img_scale = scale

        pil_img = Image.fromarray(self.preview_rgb).resize((nw, nh), Image.BILINEAR)
        self.display_photo = ImageTk.PhotoImage(pil_img)
        self.canvas.create_image(ox, oy, anchor=tk.NW, image=self.display_photo)

    # ---------------- Frame Composition Helper ----------------
    @staticmethod
    def compose_frame(
        orig_rgb: np.ndarray,
        pha: np.ndarray,
        bg_rgb01: np.ndarray,
        fg_rgb01: np.ndarray | None,
    ) -> np.ndarray:
        """
        Blend foreground (either original person RGB or solid fg_rgb01) onto bg_rgb01 using soft alpha pha in [0, 1].
        """
        pha_3 = pha[:, :, None]
        if fg_rgb01 is None:
            fg_part = (orig_rgb.astype(np.float32) / 255.0) * pha_3
        else:
            fg_part = fg_rgb01 * pha_3
        out01 = fg_part + bg_rgb01 * (1.0 - pha_3)
        return np.round(np.clip(out01 * 255.0, 0.0, 255.0)).astype(np.uint8)

    # ---------------- Matting Execution ----------------
    def _parse_max_size(self) -> int:
        val = self.max_size_var.get()
        if "720" in val:
            return 720
        if "1080" in val:
            return 1080
        return -1

    def _mode_tag(self) -> str:
        preset = self.preset_var.get()
        if preset == PRESET_GREEN_PERSON:
            return "绿底人像"
        if preset == PRESET_GREEN_WHITE:
            return "绿底白遮罩"
        if preset == PRESET_BLACK_WHITE:
            return "黑底白遮罩"
        return "自定义配色"

    def _cancel_matting(self) -> None:
        if self.is_busy:
            self.cancel_flag = True
            self.status_var.set("正在取消任务，请稍候...")

    def _start_matting(self) -> None:
        if self.is_busy:
            return
        if self.current_frame_rgb is None or not self.input_path:
            messagebox.showinfo("提示", "请先选择视频或图片素材！")
            return
        mask_255 = self._get_combined_binary_mask()
        if mask_255 is None:
            messagebox.showinfo("提示", "请先在右侧画面上【左键点击】目标人物生成绿色遮罩，再开始抠像！")
            return

        out_dir = self.save_dir_var.get().strip() or DEFAULT_RESULTS_DIR
        try:
            os.makedirs(out_dir, exist_ok=True)
        except Exception as e:
            messagebox.showerror("保存路径无效", f"无法创建保存目录:\n{out_dir}\n{e}")
            return
        self.save_dir = out_dir
        self._save_settings()

        self.is_busy = True
        self.cancel_flag = False
        self.run_btn.configure(state=tk.DISABLED, text="⏳ 正在抠像处理中...")
        self.progress_var.set(0.0)

        erode_r = int(self.erode_var.get())
        dilate_r = int(self.dilate_var.get())
        bg_rgb01 = hex_to_rgb01(self.bg_hex)
        fg_rgb01 = hex_to_rgb01(self.fg_hex) if self.fg_mode_var.get() == FG_MODE_SOLID else None
        max_size = self._parse_max_size()
        tag = self._mode_tag()

        threading.Thread(
            target=self._matting_worker,
            args=(mask_255, erode_r, dilate_r, bg_rgb01, fg_rgb01, max_size, out_dir, tag),
            daemon=True,
        ).start()

    def _matting_worker(
        self,
        mask_255: np.ndarray,
        r_erode: int,
        r_dilate: int,
        bg_rgb01: np.ndarray,
        fg_rgb01: np.ndarray | None,
        max_size: int,
        out_dir: str,
        tag: str,
    ) -> None:
        import torch
        import torch.nn.functional as F
        from matanyone2.inference.inference_core import InferenceCore
        from matanyone2.utils.device import safe_autocast
        from matanyone2.utils.inference_utils import gen_dilate, gen_erosion

        processor = None
        out_writer = None

        try:
            self.root.after(0, lambda: self.status_var.set("正在加载 MatAnyone 2 抠像主模型到 GPU..."))
            if torch.cuda.is_available():
                torch.cuda.empty_cache()

            model = self._get_or_load_matanyone2()
            processor = InferenceCore(model, cfg=model.cfg, device=self.device_str)

            mask_proc = mask_255.astype(np.float32)
            if r_dilate > 0:
                mask_proc = gen_dilate(mask_proc, r_dilate, r_dilate)
            if r_erode > 0:
                mask_proc = gen_erosion(mask_proc, r_erode, r_erode)

            base_name = os.path.splitext(os.path.basename(self.input_path))[0]
            stamp = time.strftime("%H%M%S")

            if not self.is_video:
                orig_rgb = self.current_frame_rgb
                oh, ow = orig_rgb.shape[:2]
                work_rgb = orig_rgb
                mask_tensor = torch.from_numpy(mask_proc).float().to(self.device_str)

                if max_size > 0 and min(oh, ow) > max_size:
                    nh = int(oh / min(oh, ow) * max_size)
                    nw = int(ow / min(oh, ow) * max_size)
                    work_rgb = cv2.resize(orig_rgb, (nw, nh), interpolation=cv2.INTER_AREA)
                    mask_tensor = F.interpolate(mask_tensor[None, None], size=(nh, nw), mode="nearest")[0, 0]

                n_warmup = 10
                with torch.inference_mode(), safe_autocast():
                    img_t = (torch.from_numpy(work_rgb).permute(2, 0, 1).float() / 255.0).to(self.device_str)
                    for step in range(n_warmup + 1):
                        if self.cancel_flag:
                            raise InterruptedError("用户已取消")
                        if step == 0:
                            out_prob = processor.step(img_t, mask_tensor, objects=[1])
                            out_prob = processor.step(img_t, first_frame_pred=True)
                        else:
                            out_prob = processor.step(img_t, first_frame_pred=True)
                        pct = (step + 1) / (n_warmup + 1) * 100.0
                        self.root.after(0, lambda p=pct: self.progress_var.set(p))

                    pha = processor.output_prob_to_mask(out_prob).detach().cpu().numpy()

                if pha.shape[:2] != (oh, ow):
                    pha = cv2.resize(pha, (ow, oh), interpolation=cv2.INTER_LINEAR)

                com_np = self.compose_frame(orig_rgb, pha, bg_rgb01, fg_rgb01)
                comp_out = os.path.join(out_dir, f"{base_name}_{tag}_{stamp}.png")
                Image.fromarray(com_np, mode="RGB").save(comp_out)

                if fg_rgb01 is None:
                    pha_u8 = np.round(np.clip(pha * 255.0, 0, 255)).astype(np.uint8)
                    rgba_out = os.path.join(out_dir, f"{base_name}_透明底RGBA_{stamp}.png")
                    Image.fromarray(np.dstack([orig_rgb, pha_u8]), mode="RGBA").save(rgba_out)

                self.last_out_path = comp_out
                self.preview_rgb = com_np
                self.root.after(
                    0,
                    lambda: (
                        self._redraw_canvas(),
                        self.progress_var.set(100.0),
                        self.status_var.set(f"✅ 图片抠像完成！已保存至：{comp_out}"),
                    ),
                )
            else:
                import imageio

                cap = cv2.VideoCapture(self.input_path)
                if self.start_frame_idx > 0:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, self.start_frame_idx)
                fps = self.video_fps or 25.0
                rem_frames = max(1, self.total_frames - self.start_frame_idx)
                n_warmup = 10
                total_steps = rem_frames + n_warmup

                ret, first_bgr = cap.read()
                if not ret or first_bgr is None:
                    cap.release()
                    raise RuntimeError("无法读取视频起始帧")
                first_rgb = cv2.cvtColor(first_bgr, cv2.COLOR_BGR2RGB)
                oh, ow = first_rgb.shape[:2]
                enc_w = ow if ow % 2 == 0 else ow - 1
                enc_h = oh if oh % 2 == 0 else oh - 1

                resize_hw = None
                mask_tensor = torch.from_numpy(mask_proc).float().to(self.device_str)
                if max_size > 0 and min(oh, ow) > max_size:
                    nh = int(oh / min(oh, ow) * max_size)
                    nw = int(ow / min(oh, ow) * max_size)
                    resize_hw = (nw, nh)
                    mask_tensor = F.interpolate(mask_tensor[None, None], size=(nh, nw), mode="nearest")[0, 0]

                out_temp = os.path.join(out_dir, f"{base_name}_{tag}_{stamp}_temp.mp4")
                out_final = os.path.join(out_dir, f"{base_name}_{tag}_{stamp}.mp4")

                out_writer = imageio.get_writer(
                    out_temp, fps=fps, codec="libx264", quality=8, pixelformat="yuv420p", macro_block_size=1
                )

                t_start = time.time()

                def _prep_tensor(rgb_arr: np.ndarray) -> torch.Tensor:
                    if resize_hw is not None:
                        rgb_arr = cv2.resize(rgb_arr, resize_hw, interpolation=cv2.INTER_AREA)
                    return (torch.from_numpy(rgb_arr).permute(2, 0, 1).float() / 255.0).to(self.device_str)

                with torch.inference_mode(), safe_autocast():
                    first_t = _prep_tensor(first_rgb)
                    for wi in range(n_warmup + 1):
                        if self.cancel_flag:
                            cap.release()
                            raise InterruptedError("用户已取消")
                        if wi == 0:
                            out_prob = processor.step(first_t, mask_tensor, objects=[1])
                            out_prob = processor.step(first_t, first_frame_pred=True)
                        else:
                            out_prob = processor.step(first_t, first_frame_pred=True)
                        pct = (wi + 1) / total_steps * 100.0
                        self.root.after(
                            0,
                            lambda p=pct, w=wi: (
                                self.progress_var.set(p),
                                self.status_var.set(f"正在精细化首帧发丝边缘 ({w + 1}/{n_warmup + 1})..."),
                            ),
                        )

                    frame_idx = 0
                    cur_rgb = first_rgb
                    while True:
                        if self.cancel_flag:
                            cap.release()
                            raise InterruptedError("用户已取消")
                        if frame_idx > 0:
                            ret, cur_bgr = cap.read()
                            if not ret or cur_bgr is None:
                                break
                            cur_rgb = cv2.cvtColor(cur_bgr, cv2.COLOR_BGR2RGB)
                            cur_t = _prep_tensor(cur_rgb)
                            out_prob = processor.step(cur_t)

                        pha = processor.output_prob_to_mask(out_prob).detach().cpu().numpy()
                        if resize_hw is not None:
                            pha = cv2.resize(pha, (ow, oh), interpolation=cv2.INTER_LINEAR)

                        com_np = self.compose_frame(cur_rgb, pha, bg_rgb01, fg_rgb01)
                        out_writer.append_data(com_np[:enc_h, :enc_w])

                        frame_idx += 1
                        done_steps = n_warmup + frame_idx
                        pct = min(99.0, done_steps / total_steps * 100.0)
                        elapsed = max(0.01, time.time() - t_start)
                        spd = done_steps / elapsed

                        if frame_idx % 6 == 0 or frame_idx == 1:
                            prev_copy = com_np.copy()
                            self.root.after(
                                0,
                                lambda p=pct, f=frame_idx, s=spd, img=prev_copy: (
                                    setattr(self, "preview_rgb", img),
                                    self._redraw_canvas(),
                                    self.progress_var.set(p),
                                    self.status_var.set(f"正在导出 [{tag}]: 第 {f}/{rem_frames} 帧  |  速度: {s:.2f} FPS"),
                                ),
                            )
                        else:
                            self.root.after(
                                0,
                                lambda p=pct, f=frame_idx, s=spd: (
                                    self.progress_var.set(p),
                                    self.status_var.set(f"正在导出 [{tag}]: 第 {f}/{rem_frames} 帧  |  速度: {s:.2f} FPS"),
                                ),
                            )

                cap.release()
                out_writer.close()
                out_writer = None

                # Mux original audio if present
                ffmpeg_exe = FFMPEG_EXE or find_ffmpeg_exe()
                muxed = False
                if self.start_frame_idx == 0 and ffmpeg_exe and os.path.exists(ffmpeg_exe):
                    res = subprocess.run(
                        [
                            ffmpeg_exe,
                            "-y",
                            "-i",
                            out_temp,
                            "-i",
                            self.input_path,
                            "-map",
                            "0:v:0",
                            "-map",
                            "1:a:0?",
                            "-c:v",
                            "copy",
                            "-c:a",
                            "aac",
                            "-shortest",
                            out_final,
                        ],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    )
                    if res.returncode == 0 and os.path.exists(out_final):
                        os.remove(out_temp)
                        muxed = True
                if not muxed:
                    os.replace(out_temp, out_final)

                self.last_out_path = out_final
                self.root.after(
                    0,
                    lambda: (
                        self.progress_var.set(100.0),
                        self.status_var.set(f"✅ 视频导出完成！已保存至：{out_final}"),
                    ),
                )

        except InterruptedError:
            self.root.after(0, lambda: (self.progress_var.set(0.0), self.status_var.set("⏹ 已取消当前抠像任务。")))
        except Exception as e:
            log_msg("Matting error:\n" + traceback.format_exc())
            err_s = str(e)
            self.root.after(
                0,
                lambda: (
                    self.status_var.set(f"❌ 抠像出错: {err_s}"),
                    messagebox.showerror("抠像出错", f"处理过程中发生错误:\n{err_s}"),
                ),
            )
        finally:
            try:
                if out_writer is not None:
                    out_writer.close()
            except Exception:
                pass
            del processor
            try:
                import torch

                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
            except Exception:
                pass
            self.is_busy = False
            self.root.after(0, lambda: self.run_btn.configure(state=tk.NORMAL, text="▶ 开始智能抠像"))

    # ---------------- Output Shortcuts ----------------
    def _open_results_dir(self) -> None:
        target = self.save_dir_var.get().strip() or DEFAULT_RESULTS_DIR
        os.makedirs(target, exist_ok=True)
        os.startfile(target)

    def _open_last_out(self) -> None:
        if self.last_out_path and os.path.exists(self.last_out_path):
            os.startfile(self.last_out_path)
        else:
            self._open_results_dir()


def main() -> None:
    root = tk.Tk()
    app = MatAnyone2DesktopApp(root)
    if "--selftest" in sys.argv:
        def _poll(deadline: float):
            if app.models_ready:
                print("SELFTEST_OK:", app.gpu_badge.cget("text"), flush=True)
                root.destroy()
            elif time.time() > deadline:
                print("SELFTEST_TIMEOUT", flush=True)
                root.destroy()
            else:
                root.after(200, lambda: _poll(deadline))

        root.after(200, lambda: _poll(time.time() + 15.0))
    root.mainloop()


if __name__ == "__main__":
    main()
