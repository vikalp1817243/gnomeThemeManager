# Distribution & Packaging Guide

GNOME Theme Manager supports multiple distribution formats, ordered by how cleanly they integrate with the host GNOME desktop:

| Format | Status | Recommended For | Notes |
| :--- | :--- | :--- | :--- |
| **`.deb` package** (`dist/gnome-theme-manager_<ver>_all.deb`) | Built & verified by `scripts/build_release.py` | **Ubuntu / Debian** | Installs cleanly to `/usr/lib/gnome-theme-manager`, `/usr/bin/{gnome-theme-manager,gtm}`, and `/usr/share/{applications,icons}`. Upgrades and uninstalls cleanly via `apt` / `dpkg`. |
| **Standalone tarball + `install.sh`** (`dist/gnome-theme-manager-<ver>.tar.gz`) | Built & verified by `scripts/build_release.py` | **Any GNOME distro** (no root needed) | Copies the package permanently into `~/.local/share/gnome-theme-manager/app/`. Safe to delete the extracted archive/git clone afterward. Supports clean upgrades and `--from-github`. |
| **Python wheel** (`dist/*.whl`) | Built in CI when `python3-build` is present | Developers / `pip` | Uses `[project.scripts]` (`gnome-theme-manager`, `gtm`) and `data-files` in `pyproject.toml`. |
| **Flatpak** (`packaging/flatpak/io.github.gnome_theme_manager.yml`) | Built & CLI-verified locally (GNOME `50`) | Optional sandboxed installs | Requires `flatpak-builder` and broad host permissions (`--filesystem=host`, dconf, `org.gnome.Shell.Extensions`) because the app directly modifies host themes, `~/.config/gtk-4.0`, and extensions. Host-only CLI helpers (`pkexec`, `fc-cache`, `gnome-extensions`) need `flatpak-spawn --host` wrappers before Flathub submission. |
| **AppImage** | Planned / Evaluated | Not currently recommended | Bundling GTK4 + Libadwaita + PyGObject + `fontconfig` into a portable AppImage produces a large image (~150 MB+) and frequently conflicts with host theme/EGL/GTK ABI libraries. Prefer `.deb` or the standalone tarball installer. |

## Building a Release Locally

```bash
python3 scripts/build_release.py
```

Outputs are placed in `dist/` with SHA-256 checksums in `dist/SHA256SUMS.txt`.
Tagging a commit as `v<version>` (e.g. `v2026.2.200`) triggers `.github/workflows/release.yml` to test, build, verify standalone installation, and publish a GitHub Release automatically.
