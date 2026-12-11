# Third-Party Models & Open-Source Notices

**MatAnyone2-Desktop** is an unofficial Windows native desktop GUI wrapper for MatAnyone 2. This repository does **not** redistribute upstream MatAnyone 2 source code or pretrained model checkpoints; they are fetched directly from their official upstream releases during setup.

---

## 1. Upstream AI Models

### MatAnyone 2: Scaling Video Matting via a Learned Quality Evaluator
- **Authors**: Peiqing Yang, Shangchen Zhou, Kai Hao, Qingyi Tao
- **Affiliations**: S-Lab, Nanyang Technological University & SenseTime Research, Singapore
- **Repository**: https://github.com/pq-yang/MatAnyone2
- **Project Page**: https://pq-yang.github.io/projects/MatAnyone2/
- **License**: **S-Lab License 1.0 (Non-Commercial Purpose Only)**
- **Usage**: Core video/image alpha matting inference engine (`matanyone2` package & `matanyone2.pth`).
- **Important**: Commercial use or commercial redistribution of MatAnyone 2 requires explicit written permission from the MatAnyone 2 authors.

### Segment Anything (SAM)
- **Authors / Organization**: Meta AI Research (FAIR)
- **Repository**: https://github.com/facebookresearch/segment-anything
- **License**: Apache License 2.0
- **Usage**: Interactive click-based target segmentation on the reference frame (`sam_vit_b_01ec64.pth`).

---

## 2. Core Open-Source Libraries

- **PyTorch & TorchVision** — BSD-3-Clause License — https://pytorch.org/
- **OpenCV (`opencv-python`)** — Apache License 2.0 — https://opencv.org/
- **FFmpeg / imageio-ffmpeg** — LGPLv2.1+ / GPLv2+ — https://ffmpeg.org/
- **Pillow** — HPND / MIT-CMU License — https://python-pillow.org/
- **NumPy & SciPy** — BSD-3-Clause License
- **Hydra / OmegaConf / Kornia / einops / safetensors / tqdm** — Respective MIT / Apache 2.0 / BSD licenses
