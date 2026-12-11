# MatAnyone2 Desktop

[English](README.en.md) | **简体中文**

[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11%20x64-0078D6?style=flat-square)](#环境要求)
[![Python](https://img.shields.io/badge/Python-3.10--3.12-3776AB?style=flat-square)](#环境要求)
[![GUI](https://img.shields.io/badge/GUI-Native%20Tkinter%20%2B%20C%23%20Launcher-2DC464?style=flat-square)](#为什么做原生桌面版)
[![Wrapper License](https://img.shields.io/badge/Wrapper%20License-MIT-blue?style=flat-square)](LICENSE)

**MatAnyone2 Desktop** 是为开源视频抠像模型 **[MatAnyone 2](https://github.com/pq-yang/MatAnyone2)** 打造的 **Windows 本地原生桌面客户端（非官方社区封装）**。

无需启动 Gradio / FastAPI 本地 Web 服务，也无需记命令行参数，打开桌面窗口即可通过鼠标点击框选目标（SAM）并一键完成高质量视频 / 图片人像抠像，支持透明通道导出、多种纯色/绿幕背景合成以及自定义纯色遮罩导出。

---

## 效果演示

### 原片 vs 绿底精细抠像 vs Alpha 黑底白遮罩（发丝级动态演示）

<p align="center">
  <img src="docs/assets/demo-matting-compare.gif" alt="原片 vs 绿底人像 vs 黑底白遮罩三联对比" width="900" />
</p>

### Windows 原生桌面端界面

<p align="center">
  <img src="docs/assets/ui-preview.png" alt="MatAnyone2 Desktop 原生桌面界面" width="900" />
</p>

---

## 为什么做原生桌面版？

1. **彻底免疫 Windows 代理 / TUN 回环冲突**：纯本地原生窗口，不监听 `127.0.0.1` 端口，也不依赖 `asyncio` Socket，避免开全局代理时 Gradio WebUI 卡死或无法打开的问题。
2. **原生无黑框体验**：全面适配 `pythonw.exe` 静默启动（内置 `stdout/stderr` 安全重定向防崩溃），并提供轻量级 C# 启动器源码（`launcher/Launcher.cs`），可直接编译成便携版 EXE 启动器。
3. **贴合视频剪辑师工作流**：
   - 支持视频与图片一键导入、任意帧预览与交互式正/负样本点击选区（基于 SAM）；
   - 内置常用导出预设：**绿底 + 正常人像**、**绿底 + 纯白遮罩**、**黑底 + 纯白遮罩**、**自定义前/背景色组合**及透明通道导出；
   - 自动检测并调用内置/系统 FFmpeg 保留原视频音轨；
   - 支持本地离线 `TORCH_HOME` 缓存与显存自动清理。

---

## 环境要求

- **操作系统**：Windows 10 / 11（64 位）
- **Python**：Python 3.10 – 3.12（64 位，推荐 3.12，安装时勾选 Python Launcher `py`）
- **显卡**：推荐 NVIDIA GPU（支持 CUDA 12.8，6GB+ 显存），也支持 CPU 模式运行
- **网络**：首次配置环境与下载官方模型权重时需要联网

---

## 快速开始

### 1. 一键安装环境与官方模型

在项目根目录双击运行 `setup_env.bat`，或打开终端执行：

```bat
setup_env.bat
```

脚本会自动完成：
1. 创建独立虚拟环境 `.venv`；
2. 安装 PyTorch（默认 CUDA 12.8；若无 NVIDIA 显卡请执行 `setup_env.bat cpu`）；
3. 安装桌面端依赖（`requirements.txt`）；
4. 调用 `scripts/setup_upstream.py` 从官方 GitHub 拉取锁定版本的 `pq-yang/MatAnyone2` 包与交互工具，并自动下载官方模型权重至 `pretrained_models/`：
   - `matanyone2.pth`（MatAnyone 2 官方权重）
   - `sam_vit_b_01ec64.pth`（Meta Segment Anything ViT-B 权重）

### 2. 启动客户端

双击运行：

```bat
start_desktop.bat
```

### 3. 可选：编译零依赖 C# 启动器 / 创建桌面快捷方式

- 如果你要制作便携版分发包，可直接运行 `launcher\build_launcher.bat`（利用 Windows 自带 .NET Framework `csc.exe` 编译 `MatAnyone2Desktop.exe`，无需安装 Visual Studio）。
- 运行 `scripts\create_shortcut.bat` 可一键在桌面生成带图标的快捷方式。

---

## 项目结构

```text
MatAnyone2-Desktop/
├── desktop_app.py              # Windows 原生深色主题桌面客户端主程序
├── assets/
│   └── matanyone2_app.ico      # 应用图标
├── launcher/
│   ├── Launcher.cs             # 轻量级 C# 无黑框便携启动器源码
│   └── build_launcher.bat      # 一键编译脚本（使用系统自带 csc.exe）
├── scripts/
│   ├── setup_upstream.py       # 自动拉取上游 MatAnyone2 与官方权重脚本
│   └── create_shortcut.bat     # 桌面快捷方式生成脚本
├── requirements.txt            # Python 运行依赖
├── setup_env.bat               # 一键环境与模型安装脚本
└── start_desktop.bat           # 静默启动脚本
```

---

## 致谢（Acknowledgments）

本项目仅为桌面端交互封装，核心算法能力全部归功于以下杰出的开源研究项目与团队：

- **[MatAnyone 2](https://github.com/pq-yang/MatAnyone2)** — 衷心感谢 **Peiqing Yang、Shangchen Zhou、Kai Hao、Qingyi Tao**（南洋理工大学 S-Lab & 商汤新加坡研究院）开源了如此出色的视频抠像模型与推理框架！
  - 项目主页：https://pq-yang.github.io/projects/MatAnyone2/
  - 许可证：**S-Lab License 1.0（仅限非商业用途）**
- **[Segment Anything (SAM)](https://github.com/facebookresearch/segment-anything)** — 感谢 **Meta AI Research (FAIR)** 开源 SAM 交互分割模型，使鼠标点选自动生成精准首帧遮罩成为可能（Apache-2.0 License）。
- **其他核心依赖**：[PyTorch](https://pytorch.org/)、[OpenCV](https://opencv.org/)、[FFmpeg](https://ffmpeg.org/)、[imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg)、[Pillow](https://python-pillow.org/)、[NumPy](https://numpy.org/)、[SciPy](https://scipy.org/)。

详细许可声明见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

---

## 开源协议与免责声明

- 本仓库原创的桌面端 GUI 代码、启动器与安装脚本采用 **[MIT License](LICENSE)** 开源。
- **重要提示**：本工具所调用的上游 **[MatAnyone 2](https://github.com/pq-yang/MatAnyone2)** 模型及推理代码受 **S-Lab License 1.0（非商业用途许可）** 约束。请勿将依赖 MatAnyone 2 的运行成果用于未经授权的商业用途；如需商业授权，请联系上游 MatAnyone 2 原作者团队。
