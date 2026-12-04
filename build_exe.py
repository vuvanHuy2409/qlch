"""Kịch bản đóng gói ứng dụng Thành Lương Mobile ra .EXE (Windows) hoặc .APP (macOS) bằng PyInstaller."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

# Console Windows mặc định dùng cp1252 -> không in được tiếng Việt. Ép UTF-8.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass

# Loại bỏ các gói nặng không dùng tới (nếu môi trường Python cài sẵn AI/Data Science) để bản .EXE nhẹ và nhanh
EXCLUDED_HEAVY_MODULES = [
    "torch",
    "torchvision",
    "torchaudio",
    "tensorflow",
    "transformers",
    "spacy",
    "scipy",
    "sklearn",
    "scikit-learn",
    "scikit-image",
    "ultralytics",
    "playwright",
    "matplotlib",
    "pandas",
    "polars",
    "pyarrow",
    "IPython",
    "jupyter",
    "notebook",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.Qt3DCore",
    "PySide6.QtQuick",
    "PySide6.QtQml",
]


def build_executable(onefile: bool = False) -> int:
    project_root = Path(__file__).resolve().parent
    entry_script = project_root / "main.py"

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--name",
        "ThanhLuongMobile",
    ]

    if onefile:
        cmd.append("--onefile")
    else:
        cmd.append("--onedir")

    hidden_imports = [
        "sqlite3",
        "openpyxl",
        "qrcode",
        "PIL",
        "PIL.Image",
        "PySide6.QtCore",
        "PySide6.QtGui",
        "PySide6.QtWidgets",
        "PySide6.QtPrintSupport",
    ]
    for mod in hidden_imports:
        cmd.extend(["--hidden-import", mod])

    for ex in EXCLUDED_HEAVY_MODULES:
        cmd.extend(["--exclude-module", ex])

    # Icon của file .EXE / .APP, và ảnh dùng cho cửa sổ khi chạy bản đóng gói
    assets = project_root / "app" / "assets"
    cmd.extend(["--icon", str(assets / ("icon.icns" if sys.platform == "darwin" else "icon.ico"))])
    cmd.extend(["--add-data", f"{assets / 'icon.png'}{os.pathsep}app/assets"])

    cmd.append(str(entry_script))

    print("Đang đóng gói Thành Lương Mobile với lệnh:")
    print(" ".join(cmd))
    env = os.environ.copy()
    cache_dir = project_root / "build" / ".pyinstaller_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    env["PYINSTALLER_CONFIG_DIR"] = str(cache_dir)
    result = subprocess.run(cmd, cwd=str(project_root), env=env)
    if result.returncode == 0:
        dist_dir = project_root / "dist"
        print("\n============================================================")
        print("ĐÓNG GÓI THÀNH CÔNG!")
        if os.name == "nt":
            exe_target = dist_dir / ("ThanhLuongMobile.exe" if onefile else "ThanhLuongMobile\\ThanhLuongMobile.exe")
            print(f"File chạy Windows (.EXE): {exe_target}")
        elif sys.platform == "darwin":
            print(f"Ứng dụng macOS (.APP): {dist_dir / 'ThanhLuongMobile.app'}")
        else:
            print(f"Thư mục đầu ra: {dist_dir}")
        print("Lưu ý: Dữ liệu SQLite, Xuất Excel và Sao lưu được quản lý độc lập")
        print("trong mục [9. Báo cáo & Cài đặt -> Cài đặt Thư mục Lưu trữ (.EXE)].")
        print("============================================================")
    return result.returncode


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Đóng gói Thành Lương Mobile thành .EXE / .APP")
    parser.add_argument(
        "--onefile",
        action="store_true",
        help="Đóng gói gộp thành 1 file .exe duy nhất (mặc định là --onedir khởi động nhanh hơn)",
    )
    args = parser.parse_args()
    raise SystemExit(build_executable(onefile=args.onefile))
