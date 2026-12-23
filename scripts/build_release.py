#!/usr/bin/env python3
"""Build reproducible release artifacts for GNOME Theme Manager.

Generates inside dist/:
  - gnome-theme-manager-<version>.tar.gz   (standalone release tarball with install.sh/uninstall.sh)
  - gnome-theme-manager_<version>_all.deb  (Ubuntu/Debian package, when dpkg-deb is available)
  - gnome_theme_manager-<version>-py3-none-any.whl (when wheel/build is available)
  - SHA256SUMS.txt                         (checksums for all generated artifacts)
"""

from __future__ import annotations

import hashlib
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST_DIR = ROOT / "dist"
APP_ID = "io.github.gnome_theme_manager"
PKG_NAME = "gnome-theme-manager"

TARBALL_ITEMS = (
    "gnome_theme_manager",
    "data",
    "install.sh",
    "uninstall.sh",
    "pyproject.toml",
    "README.md",
    "LICENSE",
)


def read_version() -> str:
    init_py = ROOT / "gnome_theme_manager" / "__init__.py"
    text = init_py.read_text(encoding="utf-8")
    m = re.search(r'__version__\s*=\s*"([^"]+)"', text)
    if not m:
        raise RuntimeError(f"Could not find __version__ in {init_py}")
    return m.group(1)


def _ignore_junk(_dir: str, names: list[str]) -> set[str]:
    ignored: set[str] = set()
    for name in names:
        if name in ("__pycache__", ".git", ".venv", "aiImages") or name.endswith((".pyc", ".pyo")):
            ignored.add(name)
    return ignored


def _copy_clean_tree(src: Path, dst: Path) -> None:
    if src.is_dir():
        shutil.copytree(src, dst, ignore=_ignore_junk)
    else:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)


def build_tarball(version: str) -> Path:
    top_name = f"{PKG_NAME}-{version}"
    out_path = DIST_DIR / f"{top_name}.tar.gz"
    with tempfile.TemporaryDirectory(prefix="gtm_tar_") as tmp:
        stage = Path(tmp) / top_name
        stage.mkdir(parents=True)
        for rel in TARBALL_ITEMS:
            src = ROOT / rel
            if not src.exists():
                raise FileNotFoundError(f"Missing release item: {src}")
            _copy_clean_tree(src, stage / rel)

        # Ensure scripts stay executable in the tarball
        for sh_name in ("install.sh", "uninstall.sh"):
            sh_path = stage / sh_name
            sh_path.chmod(sh_path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

        with tarfile.open(out_path, "w:gz") as tf:
            tf.add(stage, arcname=top_name)

    return out_path


def _generate_app_png(svg_path: Path, png_path: Path) -> None:
    import gi

    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf

    png_path.parent.mkdir(parents=True, exist_ok=True)
    pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(svg_path), 128, 128, True)
    if pb is None:
        raise RuntimeError(f"Failed to rasterize SVG icon: {svg_path}")
    if not pb.savev(str(png_path), "png", [], []):
        raise RuntimeError(f"Failed to write PNG icon: {png_path}")


def build_deb(version: str) -> Path | None:
    if not shutil.which("dpkg-deb"):
        print("Skipping .deb build: 'dpkg-deb' not found.", file=sys.stderr)
        return None

    out_path = DIST_DIR / f"{PKG_NAME}_{version}_all.deb"
    with tempfile.TemporaryDirectory(prefix="gtm_deb_") as tmp:
        deb_root = Path(tmp) / f"{PKG_NAME}_{version}_all"
        debian_dir = deb_root / "DEBIAN"
        lib_dir = deb_root / "usr" / "lib" / PKG_NAME
        bin_dir = deb_root / "usr" / "bin"
        apps_dir = deb_root / "usr" / "share" / "applications"
        hicolor = deb_root / "usr" / "share" / "icons" / "hicolor"
        scalable_apps = hicolor / "scalable" / "apps"
        png_apps = hicolor / "128x128" / "apps"
        scalable_actions = hicolor / "scalable" / "actions"

        for d in (debian_dir, lib_dir, bin_dir, apps_dir, scalable_apps, png_apps, scalable_actions):
            d.mkdir(parents=True, exist_ok=True)

        # Python package
        _copy_clean_tree(ROOT / "gnome_theme_manager", lib_dir / "gnome_theme_manager")

        # Launcher & gtm symlink
        launcher = bin_dir / PKG_NAME
        launcher.write_text(
            "#!/usr/bin/env bash\n"
            f'export PYTHONPATH="/usr/lib/{PKG_NAME}${{PYTHONPATH:+:$PYTHONPATH}}"\n'
            'exec /usr/bin/python3 -m gnome_theme_manager.main "$@"\n',
            encoding="utf-8",
        )
        launcher.chmod(0o755)
        (bin_dir / "gtm").symlink_to(PKG_NAME)

        # Desktop entry
        desktop_src = (ROOT / "data" / f"{APP_ID}.desktop").read_text(encoding="utf-8")
        desktop_lines = [
            f"Exec=/usr/bin/{PKG_NAME}" if line.startswith("Exec=") else line
            for line in desktop_src.splitlines()
        ]
        (apps_dir / f"{APP_ID}.desktop").write_text("\n".join(desktop_lines) + "\n", encoding="utf-8")

        # Icons (scalable app SVG + 128x128 PNG + custom action SVGs)
        svg_src = ROOT / "data" / "icons" / "hicolor" / "scalable" / "apps" / f"{APP_ID}.svg"
        shutil.copy2(svg_src, scalable_apps / f"{APP_ID}.svg")
        _generate_app_png(svg_src, png_apps / f"{APP_ID}.png")

        actions_src = ROOT / "data" / "icons" / "hicolor" / "scalable" / "actions"
        if actions_src.is_dir():
            for svg_file in sorted(actions_src.glob("gtm-*.svg")):
                shutil.copy2(svg_file, scalable_actions / svg_file.name)

        # Debian metadata
        control = (
            f"Package: {PKG_NAME}\n"
            f"Version: {version}\n"
            "Section: utils\n"
            "Priority: optional\n"
            "Architecture: all\n"
            "Maintainer: GNOME Theme Manager Maintainers <https://github.com/vikalp1817243/gnomeThemeManager>\n"
            "Depends: python3 (>= 3.10), python3-gi, gir1.2-gtk-4.0, gir1.2-adw-1, gir1.2-gdkpixbuf-2.0, libglib2.0-bin, fontconfig\n"
            "Recommends: gnome-shell, zstd, 7zip | p7zip-full, flatpak, pkexec | policykit-1\n"
            "Homepage: https://github.com/vikalp1817243/gnomeThemeManager\n"
            "Description: All-in-one GUI and CLI for Ubuntu and GNOME theming\n"
            " Install and manage GTK3, GTK4/Libadwaita, and GNOME Shell themes,\n"
            " icon packs, cursor packs, fonts, wallpapers, Ubuntu Dock settings,\n"
            " desktop profiles, and extensions from one GTK4/Libadwaita app or CLI.\n"
        )
        (debian_dir / "control").write_text(control, encoding="utf-8")

        cache_script = (
            "#!/bin/sh\n"
            "set -e\n"
            "if command -v update-desktop-database >/dev/null 2>&1; then\n"
            "  update-desktop-database -q /usr/share/applications || true\n"
            "fi\n"
            "if command -v gtk-update-icon-cache >/dev/null 2>&1; then\n"
            "  gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true\n"
            "fi\n"
        )
        for hook in ("postinst", "postrm"):
            hp = debian_dir / hook
            hp.write_text(cache_script, encoding="utf-8")
            hp.chmod(0o755)

        subprocess.run(
            ["dpkg-deb", "--build", "--root-owner-group", str(deb_root), str(out_path)],
            check=True,
        )

    return out_path


def build_wheel() -> Path | None:
    try:
        import build  # noqa: F401
    except ImportError:
        print("Note: Skipping .whl build ('build' package not installed).", file=sys.stderr)
        return None

    before = set(DIST_DIR.glob("*.whl"))
    subprocess.run(
        [sys.executable, "-m", "build", "--wheel", "--no-isolation", "--outdir", str(DIST_DIR)],
        cwd=str(ROOT),
        check=True,
    )
    after = set(DIST_DIR.glob("*.whl"))
    new_wheels = sorted(after - before)
    return new_wheels[0] if new_wheels else None


def write_checksums(artifacts: list[Path]) -> Path:
    sums_path = DIST_DIR / "SHA256SUMS.txt"
    lines: list[str] = []
    for path in sorted(artifacts, key=lambda p: p.name):
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        lines.append(f"{digest}  {path.name}")
    sums_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return sums_path


def main() -> int:
    version = read_version()
    if DIST_DIR.exists():
        shutil.rmtree(DIST_DIR)
    DIST_DIR.mkdir(parents=True, exist_ok=True)

    artifacts: list[Path] = []
    tarball = build_tarball(version)
    artifacts.append(tarball)
    print(f"Built tarball: {tarball}")

    deb = build_deb(version)
    if deb is not None:
        artifacts.append(deb)
        print(f"Built .deb:    {deb}")

    whl = build_wheel()
    if whl is not None:
        artifacts.append(whl)
        print(f"Built wheel:   {whl}")

    sums = write_checksums(artifacts)
    print(f"Checksums:     {sums}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
