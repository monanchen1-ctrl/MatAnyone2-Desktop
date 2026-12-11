"""Fetch pinned upstream MatAnyone 2 runtime files and official pretrained weights.

This repository only distributes the Windows native desktop GUI wrapper.
Running this script installs the upstream `matanyone2` Python package from
https://github.com/pq-yang/MatAnyone2, extracts `hugging_face/tools/` needed
for interactive SAM prompts, and downloads the official pretrained checkpoints
into `pretrained_models/`.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
PRETRAINED_DIR = ROOT / "pretrained_models"
HF_TOOLS_DIR = ROOT / "hugging_face" / "tools"

MATANYONE2_COMMIT = "0079197acd6d16a741f71558809c06c586c579e0"
MATANYONE2_ZIP_URL = f"https://codeload.github.com/pq-yang/MatAnyone2/zip/{MATANYONE2_COMMIT}"

WEIGHTS = {
    "matanyone2.pth": "https://github.com/pq-yang/MatAnyone2/releases/download/v1.0.0/matanyone2.pth",
    "sam_vit_b_01ec64.pth": "https://dl.fbaipublicfiles.com/segment_anything/sam_vit_b_01ec64.pth",
}


def download_file(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    done = part.stat().st_size if part.exists() else 0
    headers = {"Range": f"bytes={done}-"} if done > 0 else {}
    print(f"[download] {dest.name} <- {url}", flush=True)
    with urlopen(Request(url, headers=headers), timeout=60) as resp:
        if resp.status != 206:
            done = 0
        total = resp.headers.get("Content-Length")
        total_bytes = (int(total) + done) if total and total.isdigit() else 0
        mode = "ab" if done > 0 else "wb"
        with part.open(mode) as fh:
            while True:
                chunk = resp.read(1024 * 1024)
                if not chunk:
                    break
                fh.write(chunk)
                done += len(chunk)
                if total_bytes > 0:
                    pct = done * 100.0 / total_bytes
                    print(f"\r  {dest.name}: {done / 1048576:.1f} / {total_bytes / 1048576:.1f} MB ({pct:.1f}%)", end="", flush=True)
    print("", flush=True)
    part.replace(dest)


def install_upstream_matanyone2() -> None:
    with TemporaryDirectory() as tmp:
        archive = Path(tmp) / "matanyone2.zip"
        download_file(MATANYONE2_ZIP_URL, archive)
        with ZipFile(archive) as zf:
            zf.extractall(tmp)
        project_dir = Path(tmp) / f"MatAnyone2-{MATANYONE2_COMMIT}"

        # Fix duplicate config entry in Hatchling wheel config for newer hatchling versions
        pyproject = project_dir / "pyproject.toml"
        text = pyproject.read_text(encoding="utf-8")
        text = text.replace('"matanyone2/config" = "matanyone2/config"\n', "")
        pyproject.write_text(text, encoding="utf-8")

        print("[install] Installing upstream matanyone2 package (--no-deps)...", flush=True)
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "--no-deps", "--force-reinstall", str(project_dir)],
            check=True,
        )

        # Copy hugging_face/tools needed by desktop_app.py (SamControler)
        src_tools = project_dir / "hugging_face" / "tools"
        if src_tools.is_dir():
            if HF_TOOLS_DIR.exists():
                shutil.rmtree(HF_TOOLS_DIR)
            HF_TOOLS_DIR.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(src_tools, HF_TOOLS_DIR)
            print(f"[sync] Extracted interactive SAM helper tools to {HF_TOOLS_DIR}", flush=True)


def download_weights() -> None:
    PRETRAINED_DIR.mkdir(parents=True, exist_ok=True)
    for name, url in WEIGHTS.items():
        target = PRETRAINED_DIR / name
        if target.is_file() and target.stat().st_size > 1_000_000:
            print(f"[skip] {name} already exists ({target.stat().st_size / 1048576:.1f} MB)", flush=True)
            continue
        download_file(url, target)


def main() -> None:
    parser = argparse.ArgumentParser(description="Setup upstream MatAnyone 2 runtime and weights.")
    parser.add_argument("--skip-weights", action="store_true", help="Only install Python code, skip checkpoint downloads.")
    args = parser.parse_args()

    install_upstream_matanyone2()
    if not args.skip_weights:
        download_weights()
    print("[done] Upstream MatAnyone 2 setup completed.", flush=True)


if __name__ == "__main__":
    main()
