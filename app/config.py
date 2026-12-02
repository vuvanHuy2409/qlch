"""Quản lý cấu hình khởi động và đường dẫn lưu trữ tương thích đóng gói .EXE / .APP."""

from __future__ import annotations

import json
import os
import shutil
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

DEFAULT_SHOP_NAME = "Thành Lương Mobile"
DB_FILENAME = "thanh_luong_mobile.db"


def is_frozen() -> bool:
    """Kiểm tra ứng dụng đang chạy từ bản đóng gói PyInstaller (.exe / .app)."""
    return bool(getattr(sys, "frozen", False))


def get_bundle_dir() -> Path:
    """Thư mục chứa tài nguyên đóng gói tĩnh (icon, style, dữ liệu mẫu)."""
    if is_frozen() and hasattr(sys, "_MEIPASS"):
        return Path(getattr(sys, "_MEIPASS")).resolve()
    return Path(__file__).resolve().parent.parent


def get_executable_dir() -> Path:
    """Thư mục chứa file thực thi .exe (hoặc thư mục gốc dự án khi chạy mã nguồn)."""
    if is_frozen():
        exe_path = Path(sys.executable).resolve()
        # Trên macOS .app bundle: .../ThanhLuongMobile.app/Contents/MacOS/ThanhLuongMobile
        if sys.platform == "darwin" and ".app/Contents/MacOS" in str(exe_path):
            return exe_path.parents[3]
        return exe_path.parent
    return Path(__file__).resolve().parent.parent


def _is_writable_dir(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write_test_tlm"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except Exception:
        return False


def get_os_user_config_dir() -> Path:
    """Thư mục cấu hình chuẩn của hệ điều hành cho ứng dụng Desktop."""
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA", str(Path.home())))
        return base / "ThanhLuongMobile"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "ThanhLuongMobile"
    return Path.home() / ".config" / "ThanhLuongMobile"


def get_default_storage_root() -> Path:
    """Chọn thư mục lưu trữ mặc định thông minh (ưu tiên cạnh dự án/.exe nếu có quyền ghi)."""
    exe_dir = get_executable_dir()
    candidate = exe_dir / "storage"
    if _is_writable_dir(candidate):
        return candidate
    docs = Path.home() / "Documents" / "ThanhLuongMobile"
    docs.mkdir(parents=True, exist_ok=True)
    return docs


@dataclass
class StoragePathsConfig:
    data_dir: str
    export_dir: str
    backup_dir: str
    portable_mode: bool = False

    @property
    def data_path(self) -> Path:
        return Path(self.data_dir).expanduser().resolve()

    @property
    def uploads_path(self) -> Path:
        return self.data_path / "uploads"

    @property
    def db_file_path(self) -> Path:
        return self.data_path / DB_FILENAME

    @property
    def export_path(self) -> Path:
        return Path(self.export_dir).expanduser().resolve()

    @property
    def backup_path(self) -> Path:
        return Path(self.backup_dir).expanduser().resolve()

    def ensure_directories(self) -> None:
        self.data_path.mkdir(parents=True, exist_ok=True)
        self.uploads_path.mkdir(parents=True, exist_ok=True)
        self.export_path.mkdir(parents=True, exist_ok=True)
        self.backup_path.mkdir(parents=True, exist_ok=True)


class PathManager:
    """Quản lý đọc/ghi và di chuyển thư mục lưu trữ cho ứng dụng Thành Lương Mobile."""

    _instance: Optional[StoragePathsConfig] = None

    @classmethod
    def get_bootstrap_file(cls) -> Path:
        env_override = os.environ.get("TLM_CONFIG_FILE")
        if env_override:
            p = Path(env_override).expanduser().resolve()
            p.parent.mkdir(parents=True, exist_ok=True)
            return p

        portable_cfg = get_executable_dir() / "portable_config.json"
        if portable_cfg.exists():
            try:
                raw = json.loads(portable_cfg.read_text(encoding="utf-8"))
                if raw.get("portable_mode"):
                    return portable_cfg
            except Exception:
                pass

        cfg_dir = get_os_user_config_dir()
        if _is_writable_dir(cfg_dir):
            return cfg_dir / "bootstrap_config.json"

        local_cfg_dir = get_executable_dir() / "storage"
        local_cfg_dir.mkdir(parents=True, exist_ok=True)
        return local_cfg_dir / "bootstrap_config.json"

    @classmethod
    def load(cls, force_reload: bool = False) -> StoragePathsConfig:
        if cls._instance is not None and not force_reload:
            return cls._instance

        env_storage = os.environ.get("TLM_STORAGE_ROOT")
        if env_storage:
            root = Path(env_storage).expanduser().resolve()
            cfg = StoragePathsConfig(
                data_dir=str(root / "data"),
                export_dir=str(root / "exports"),
                backup_dir=str(root / "backups"),
                portable_mode=False,
            )
            cfg.ensure_directories()
            cls._instance = cfg
            return cfg

        cfg_file = cls.get_bootstrap_file()
        if cfg_file.exists():
            try:
                raw = json.loads(cfg_file.read_text(encoding="utf-8"))
                cfg = StoragePathsConfig(
                    data_dir=raw["data_dir"],
                    export_dir=raw["export_dir"],
                    backup_dir=raw["backup_dir"],
                    portable_mode=bool(raw.get("portable_mode", False)),
                )
                cfg.ensure_directories()
                cls._instance = cfg
                return cfg
            except Exception:
                pass

        default_root = get_default_storage_root()
        cfg = StoragePathsConfig(
            data_dir=str(default_root / "data"),
            export_dir=str(default_root / "exports"),
            backup_dir=str(default_root / "backups"),
            portable_mode=False,
        )
        cfg.ensure_directories()
        cls.save(cfg)
        return cfg

    @classmethod
    def save(cls, cfg: StoragePathsConfig) -> Path:
        cfg.ensure_directories()
        portable_file = get_executable_dir() / "portable_config.json"

        if cfg.portable_mode and not os.environ.get("TLM_CONFIG_FILE"):
            target = portable_file
        else:
            if portable_file.exists():
                try:
                    portable_file.unlink()
                except Exception:
                    pass
            target = cls.get_bootstrap_file()

        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(asdict(cfg), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        cls._instance = cfg
        return target

    @classmethod
    def update_paths(
        cls,
        new_data_dir: str,
        new_export_dir: str,
        new_backup_dir: str,
        portable_mode: bool = False,
        migrate_existing_data: bool = True,
    ) -> StoragePathsConfig:
        """Cập nhật đường dẫn lưu trữ và tuỳ chọn sao chép CSDL SQLite sang thư mục mới."""
        old_cfg = cls.load()
        new_cfg = StoragePathsConfig(
            data_dir=str(Path(new_data_dir).expanduser().resolve()),
            export_dir=str(Path(new_export_dir).expanduser().resolve()),
            backup_dir=str(Path(new_backup_dir).expanduser().resolve()),
            portable_mode=portable_mode,
        )
        new_cfg.ensure_directories()

        if migrate_existing_data and old_cfg.data_path != new_cfg.data_path:
            old_db = old_cfg.db_file_path
            new_db = new_cfg.db_file_path
            if old_db.exists() and not new_db.exists():
                import sqlite3

                src_conn = sqlite3.connect(str(old_db))
                dst_conn = sqlite3.connect(str(new_db))
                try:
                    src_conn.backup(dst_conn)
                finally:
                    dst_conn.close()
                    src_conn.close()
            if old_cfg.uploads_path.exists():
                for item in old_cfg.uploads_path.iterdir():
                    dest = new_cfg.uploads_path / item.name
                    if item.is_file() and not dest.exists():
                        shutil.copy2(item, dest)

        cls.save(new_cfg)
        return new_cfg

    @classmethod
    def set_portable_near_exe(cls, migrate_existing_data: bool = True) -> StoragePathsConfig:
        """Đặt nhanh toàn bộ thư mục lưu trữ nằm ngay cạnh file .exe (Chế độ Portable)."""
        base = get_executable_dir() / "ThanhLuongMobile_Data"
        return cls.update_paths(
            new_data_dir=str(base / "Data"),
            new_export_dir=str(base / "Exports"),
            new_backup_dir=str(base / "Backups"),
            portable_mode=True,
            migrate_existing_data=migrate_existing_data,
        )
