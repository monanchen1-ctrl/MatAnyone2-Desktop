# MatAnyone2 Desktop

**English** | [简体中文](README.zh-CN.md)

[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11%20x64-0078D6?style=flat-square)](#requirements)
[![Python](https://img.shields.io/badge/Python-3.10--3.12-3776AB?style=flat-square)](#requirements)
[![GUI](https://img.shields.io/badge/GUI-Native%20Tkinter%20%2B%20C%23%20Launcher-2DC464?style=flat-square)](#why-a-native-desktop-client)
[![Wrapper License](https://img.shields.io/badge/Wrapper%20License-MIT-blue?style=flat-square)](LICENSE)

**MatAnyone2 Desktop** is an unofficial, native Windows desktop GUI client for **[MatAnyone 2](https://github.com/pq-yang/MatAnyone2)** — no Gradio server, no localhost port binding, and no CLI flags required.

Import any video or image, click to select your subject using SAM, and export high-precision video mattes with green screen, custom background/foreground colors, solid matte masks, or alpha channels.

---

## Demo

### Input vs. Green Screen Matting vs. Alpha Matte (Hair-Level Precision)

<p align="center">
  <img src="docs/assets/demo-matting-compare.gif" alt="Input vs Green Screen vs Alpha Matte Comparison" width="900" />
</p>

### Native Windows Desktop UI

<p align="center">
  <img src="docs/assets/ui-preview.png" alt="MatAnyone2 Desktop UI" width="900" />
</p>

---

## Why a Native Desktop Client?

- **Immune to Localhost / TUN Proxy Conflicts**: Runs purely as a native Windows GUI without Gradio/FastAPI servers or `127.0.0.1` sockets.
- **Console-Free Launch**: Fully compatible with `pythonw.exe` (safe `stdout/stderr` redirection) and ships with a lightweight C# launcher (`launcher/Launcher.cs`) for portable builds.
- **Editor-Friendly Presets**: Green screen + subject, green screen + white mask, black background + white mask, custom hex color combos, and automatic FFmpeg audio muxing.
- **Offline & Low-VRAM Friendly**: Supports local `TORCH_HOME` cache and automatic CUDA memory cleanup after each job.

---

## Requirements

- Windows 10 / 11 (64-bit)
- Python 3.10 – 3.12 (64-bit, with `py` launcher)
- NVIDIA GPU with CUDA 12.8 driver recommended (CPU fallback supported via `setup_env.bat cpu`)

---

## Quick Start

1. **Install environment, upstream MatAnyone 2, and official checkpoints**:
   ```bat
   setup_env.bat
   ```
   *(Use `setup_env.bat cpu` if you do not have an NVIDIA GPU.)*
2. **Launch the desktop client**:
   ```bat
   start_desktop.bat
   ```
3. *(Optional)* Compile the C# portable launcher with Windows built-in `csc.exe`:
   ```bat
   launcher\build_launcher.bat
   ```
4. *(Optional)* Create a desktop shortcut:
   ```bat
   scripts\create_shortcut.bat
   ```

---

## Project Structure

```text
MatAnyone2-Desktop/
├── desktop_app.py              # Native Windows dark-theme desktop GUI
├── assets/
│   └── matanyone2_app.ico      # Application icon
├── docs/assets/                # Demo GIF & UI preview
├── launcher/
│   ├── Launcher.cs             # Lightweight C# console-free portable launcher
│   └── build_launcher.bat      # One-click build via system csc.exe
├── scripts/
│   ├── setup_upstream.py       # Fetches pinned MatAnyone 2 & official checkpoints
│   └── create_shortcut.bat     # Desktop shortcut creator
├── requirements.txt            # Python runtime dependencies
├── setup_env.bat               # One-click environment & weight installer
└── start_desktop.bat           # Console-free launcher script
```

---

## Acknowledgments

This repository only provides the desktop UI wrapper. All credit for the core video matting and segmentation models belongs to the original authors:

- **[MatAnyone 2](https://github.com/pq-yang/MatAnyone2)** — Peiqing Yang, Shangchen Zhou, Kai Hao, Qingyi Tao (S-Lab, NTU & SenseTime Research). Licensed under **S-Lab License 1.0 (Non-Commercial Purpose Only)**.
- **[Segment Anything (SAM)](https://github.com/facebookresearch/segment-anything)** — Meta AI Research (FAIR). Licensed under Apache-2.0 License.
- **Core Libraries**: PyTorch, OpenCV, FFmpeg / imageio-ffmpeg, Pillow, NumPy, SciPy.

See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for full notices.

---

## License

- The desktop GUI wrapper, launcher, and setup scripts in this repository are released under the **[MIT License](LICENSE)**.
- The upstream **MatAnyone 2** model and inference code remain under the **S-Lab License 1.0 (Non-Commercial Use Only)**. Commercial use requires separate permission from the MatAnyone 2 authors.
