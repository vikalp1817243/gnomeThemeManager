"""Smart asset detection and safe archive extraction for themes, icons, cursors, fonts, and wallpapers."""

from __future__ import annotations

import configparser
import os
import shutil
import stat
import subprocess
import tarfile
import tempfile
import zipfile
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional


class AssetType(str, Enum):
    GTK_THEME = "gtk_theme"
    ICON_THEME = "icon_theme"
    CURSOR_THEME = "cursor_theme"
    FONT = "font"
    WALLPAPER = "wallpaper"


ARCHIVE_SUFFIXES = (
    ".tar.gz",
    ".tgz",
    ".tar.xz",
    ".txz",
    ".tar.bz2",
    ".tbz2",
    ".tar.zst",
    ".tar",
    ".zip",
    ".7z",
)

FONT_EXTENSIONS = {".ttf", ".otf", ".ttc"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
MAX_EXTRACTED_BYTES = 1024 * 1024 * 1024  # 1 GiB zip/archive bomb guard


@dataclass
class DetectedAsset:
    """Represents an installable theme, icon, cursor, font, or wallpaper asset."""

    name: str
    asset_type: AssetType
    source_path: Path
    has_gtk3: bool = False
    has_gtk4: bool = False
    has_shell: bool = False
    has_cursors: bool = False
    details: str = ""
    extra_files: list[Path] = field(default_factory=list)


def is_archive(path: Path) -> bool:
    name_lower = path.name.lower()
    return any(name_lower.endswith(ext) for ext in ARCHIVE_SUFFIXES)


def _archive_stem(path: Path) -> str:
    name = path.name
    lower = name.lower()
    for ext in sorted(ARCHIVE_SUFFIXES, key=len, reverse=True):
        if lower.endswith(ext):
            stem = name[: len(name) - len(ext)]
            return stem or path.stem
    return path.stem


def _validate_member_path(member_name: str, dest_dir: Path) -> Path:
    """Ensure an archive member name is relative and stays strictly within dest_dir."""
    if "\x00" in member_name:
        raise ValueError(f"Null byte in archive path: {member_name!r}")
    normalized = member_name.replace("\\", "/")
    if normalized.startswith("/"):
        raise ValueError(f"Absolute path in archive: {member_name}")
    parts = Path(normalized).parts
    if ".." in parts:
        raise ValueError(f"Path traversal in archive: {member_name}")
    dest_resolved = dest_dir.resolve()
    member_path = (dest_dir / normalized).resolve()
    if member_path != dest_resolved and not str(member_path).startswith(str(dest_resolved) + os.sep):
        raise ValueError(f"Unsafe path in archive: {member_name}")
    return member_path


def _safe_extract_tar(archive_path: Path, dest_dir: Path) -> None:
    if archive_path.name.lower().endswith(".tar.zst"):
        if not shutil.which("tar") or not shutil.which("zstd"):
            raise RuntimeError("Extracting .tar.zst requires both 'tar' and 'zstd' installed.")
        listed = subprocess.run(
            ["tar", "--use-compress-program=zstd", "-tvf", str(archive_path)],
            check=True,
            capture_output=True,
            text=True,
        )
        total_size = 0
        for line in listed.stdout.splitlines():
            parts = line.split(None, 5)
            if len(parts) < 6:
                continue
            perms, _owner, size_str, _date, _time, rest = parts
            if perms.startswith("l") or perms.startswith("h"):
                member_name = rest.split(" -> ", 1)[0]
            else:
                member_name = rest
            if member_name:
                _validate_member_path(member_name, dest_dir)
            if size_str.isdigit():
                total_size += int(size_str)
                if total_size > MAX_EXTRACTED_BYTES:
                    raise ValueError("Archive exceeds maximum allowed uncompressed size (1 GiB).")
        subprocess.run(
            [
                "tar",
                "--use-compress-program=zstd",
                "--no-same-owner",
                "--no-same-permissions",
                "-xf",
                str(archive_path),
                "-C",
                str(dest_dir),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        return

    with tarfile.open(archive_path, "r:*") as tf:
        total_size = 0
        for member in tf.getmembers():
            _validate_member_path(member.name, dest_dir)
            total_size += max(0, member.size)
            if total_size > MAX_EXTRACTED_BYTES:
                raise ValueError("Archive exceeds maximum allowed uncompressed size (1 GiB).")
        tf.extractall(dest_dir, filter="data")


def _safe_extract_zip(archive_path: Path, dest_dir: Path) -> None:
    with zipfile.ZipFile(archive_path, "r") as zf:
        total_size = 0
        for info in zf.infolist():
            _validate_member_path(info.filename, dest_dir)
            mode = info.external_attr >> 16
            if stat.S_ISLNK(mode):
                raise ValueError(f"Unsafe symlink entry in zip archive: {info.filename}")
            total_size += max(0, info.file_size)
            if total_size > MAX_EXTRACTED_BYTES:
                raise ValueError("Zip archive exceeds maximum allowed uncompressed size (1 GiB).")
        zf.extractall(dest_dir)


def _safe_extract_7z(archive_path: Path, dest_dir: Path) -> None:
    if not shutil.which("7z"):
        raise RuntimeError("Extracting .7z archives requires '7z' (p7zip-full) to be installed.")
    listed = subprocess.run(
        ["7z", "l", "-slt", str(archive_path)],
        check=True,
        capture_output=True,
        text=True,
    )
    total_size = 0
    for line in listed.stdout.splitlines():
        if line.startswith("Path = "):
            member_path = line.split("=", 1)[1].strip()
            if member_path and Path(member_path).resolve() != archive_path.resolve():
                _validate_member_path(member_path, dest_dir)
        elif line.startswith("Symbolic Link = ") and line.split("=", 1)[1].strip():
            raise ValueError("Unsafe symlink entry in 7z archive.")
        elif line.startswith("Size = "):
            val = line.split("=", 1)[1].strip()
            if val.isdigit():
                total_size += int(val)
                if total_size > MAX_EXTRACTED_BYTES:
                    raise ValueError("7z archive exceeds maximum allowed uncompressed size (1 GiB).")
    subprocess.run(
        ["7z", "x", f"-o{dest_dir}", "-y", "-snl-", str(archive_path)],
        check=True,
        capture_output=True,
        text=True,
    )


def extract_archive(archive_path: Path, dest_dir: Path) -> Path:
    """Safely extract an archive into dest_dir and return dest_dir."""
    name_lower = archive_path.name.lower()
    if name_lower.endswith(".zip"):
        _safe_extract_zip(archive_path, dest_dir)
    elif name_lower.endswith(".7z"):
        _safe_extract_7z(archive_path, dest_dir)
    elif any(name_lower.endswith(ext) for ext in ARCHIVE_SUFFIXES):
        _safe_extract_tar(archive_path, dest_dir)
    else:
        raise ValueError(f"Unsupported archive format: {archive_path.name}")
    return dest_dir


def _parse_index_theme(index_file: Path) -> configparser.ConfigParser:
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        text = index_file.read_text(encoding="utf-8", errors="replace")
        cp.read_string(text)
    except Exception:
        pass
    return cp


def _classify_directory(directory: Path) -> Optional[DetectedAsset]:
    """Check if a directory is directly a GTK/Shell theme, Icon theme, or Cursor theme."""
    if not directory.is_dir() or directory.is_symlink():
        return None

    entries = {p.name for p in directory.iterdir()}
    has_gtk3 = "gtk-3.0" in entries and (directory / "gtk-3.0").is_dir()
    has_gtk4 = "gtk-4.0" in entries and (directory / "gtk-4.0").is_dir()
    has_gtk2 = "gtk-2.0" in entries and (directory / "gtk-2.0").is_dir()
    has_shell = "gnome-shell" in entries and (directory / "gnome-shell").is_dir()
    has_cursors = "cursors" in entries and (directory / "cursors").is_dir()
    has_index = "index.theme" in entries and (directory / "index.theme").is_file()
    has_cursor_theme = "cursor.theme" in entries and (directory / "cursor.theme").is_file()

    is_metatheme = False
    is_icon_index = False

    if has_index:
        cp = _parse_index_theme(directory / "index.theme")
        if cp.has_section("X-GNOME-Metatheme"):
            is_metatheme = True
        if cp.has_section("Icon Theme"):
            if cp.has_option("Icon Theme", "Directories"):
                dirs_val = cp.get("Icon Theme", "Directories", fallback="").strip()
                if dirs_val:
                    is_icon_index = True

    # 1. GTK / GNOME Shell theme
    if has_gtk3 or has_gtk4 or has_gtk2 or has_shell or is_metatheme:
        parts = []
        if has_gtk3:
            parts.append("GTK3")
        if has_gtk4:
            parts.append("GTK4")
        if has_shell:
            parts.append("GNOME Shell")
        if has_gtk2:
            parts.append("GTK2")
        return DetectedAsset(
            name=directory.name,
            asset_type=AssetType.GTK_THEME,
            source_path=directory,
            has_gtk3=has_gtk3,
            has_gtk4=has_gtk4,
            has_shell=has_shell,
            details=", ".join(parts) if parts else "GTK Theme",
        )

    # 2. Icon theme (may also include cursors)
    if is_icon_index:
        details = "Icon Theme" + (" + Cursors" if has_cursors else "")
        return DetectedAsset(
            name=directory.name,
            asset_type=AssetType.ICON_THEME,
            source_path=directory,
            has_cursors=has_cursors,
            details=details,
        )

    # 3. Cursor-only theme
    if has_cursors or has_cursor_theme:
        return DetectedAsset(
            name=directory.name,
            asset_type=AssetType.CURSOR_THEME,
            source_path=directory,
            has_cursors=True,
            details="Cursor Theme",
        )

    return None


def _scan_directory_tree(
    root: Path,
    max_depth: int = 4,
    fallback_name: Optional[str] = None,
) -> list[DetectedAsset]:
    """Recursively find installable theme/icon/cursor/font/wallpaper assets in root."""
    assets: list[DetectedAsset] = []

    def _walk(current: Path, depth: int) -> None:
        if depth > max_depth or not current.is_dir() or current.is_symlink():
            return
        if current.name.startswith(".") or current.name == "__MACOSX":
            return

        classified = _classify_directory(current)
        if classified is not None:
            assets.append(classified)
            return  # Don't descend into an already-classified theme directory

        for child in sorted(current.iterdir()):
            if child.is_dir() and not child.is_symlink():
                _walk(child, depth + 1)

    _walk(root, 0)

    # If no structured theme/icon/cursor directories were found, check for fonts or wallpapers
    if not assets:
        font_files: list[Path] = []
        image_files: list[Path] = []
        for p in sorted(root.rglob("*")):
            if any(part.startswith(".") or part == "__MACOSX" for part in p.parts):
                continue
            if p.is_symlink():
                continue
            if p.is_file():
                ext = p.suffix.lower()
                if ext in FONT_EXTENSIONS:
                    font_files.append(p)
                elif ext in IMAGE_EXTENSIONS:
                    image_files.append(p)

        if font_files:
            # Prefer a meaningful single top-level directory inside extracted root, else fallback_name
            pack_name = fallback_name or root.name
            top_dirs = [c for c in root.iterdir() if c.is_dir() and not c.name.startswith(".") and c.name != "__MACOSX"]
            if len(top_dirs) == 1 and fallback_name:
                pack_name = top_dirs[0].name
            assets.append(
                DetectedAsset(
                    name=pack_name,
                    asset_type=AssetType.FONT,
                    source_path=root,
                    details=f"{len(font_files)} font file(s)",
                    extra_files=font_files,
                )
            )
        elif image_files:
            for img in image_files:
                assets.append(
                    DetectedAsset(
                        name=img.stem,
                        asset_type=AssetType.WALLPAPER,
                        source_path=img,
                        details=f"Wallpaper ({img.suffix.lower().lstrip('.')})",
                    )
                )

    return assets


class DetectionSession:
    """Context-managed detection session that cleans up temporary extraction directories."""

    def __init__(self, input_path: Path):
        self.input_path = input_path.expanduser().resolve()
        self._temp_dir: Optional[tempfile.TemporaryDirectory] = None
        self.assets: list[DetectedAsset] = []

    def __enter__(self) -> "DetectionSession":
        self.detect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.cleanup()

    def cleanup(self) -> None:
        if self._temp_dir is not None:
            self._temp_dir.cleanup()
            self._temp_dir = None

    def detect(self) -> list[DetectedAsset]:
        if not self.input_path.exists():
            raise FileNotFoundError(f"Path does not exist: {self.input_path}")

        if self.input_path.is_file():
            ext = self.input_path.suffix.lower()
            if ext in FONT_EXTENSIONS:
                self.assets = [
                    DetectedAsset(
                        name=self.input_path.stem,
                        asset_type=AssetType.FONT,
                        source_path=self.input_path,
                        details=f"Font file ({ext.lstrip('.')})",
                        extra_files=[self.input_path],
                    )
                ]
                return self.assets

            if ext in IMAGE_EXTENSIONS:
                self.assets = [
                    DetectedAsset(
                        name=self.input_path.stem,
                        asset_type=AssetType.WALLPAPER,
                        source_path=self.input_path,
                        details=f"Wallpaper ({ext.lstrip('.')})",
                    )
                ]
                return self.assets

            if is_archive(self.input_path):
                self._temp_dir = tempfile.TemporaryDirectory(prefix="gtm_extract_")
                try:
                    extract_dir = Path(self._temp_dir.name)
                    extract_archive(self.input_path, extract_dir)
                    self.assets = _scan_directory_tree(
                        extract_dir,
                        fallback_name=_archive_stem(self.input_path),
                    )
                except Exception:
                    self.cleanup()
                    raise
                return self.assets

            raise ValueError(f"Unsupported file type: {self.input_path.name}")

        # Directory
        self.assets = _scan_directory_tree(self.input_path, fallback_name=self.input_path.name)
        return self.assets
