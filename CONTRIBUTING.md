# Contributing to GNOME Theme Manager

Thank you for your interest in contributing to **GNOME Theme Manager**! This guide covers how to set up a development environment, run checks, follow project conventions, and submit pull requests.

---

## Development Setup

### Prerequisites

Make sure your system has the standard GNOME/GTK4 runtime packages installed:

- **Python** 3.10+ (tested on Python 3.14.4)
- **PyGObject** (`python3-gi`) with `Gtk 4.0` and `Adw 1` bindings
- `gsettings` (`libglib2.0-bin`)
- `gnome-extensions` (`gnome-shell`)
- Optional (for extra archive formats & Flatpak features): `zstd`, `p7zip-full`, `flatpak`

No `pip` dependencies are required. The project intentionally uses the Python standard library plus system PyGObject bindings.

### Clone and Run Locally

```bash
git clone <your-fork-url> gnomeThemeManager
cd gnomeThemeManager

# Run GUI directly from the source tree
/usr/bin/python3 -m gnome_theme_manager.main

# Run CLI commands directly
/usr/bin/python3 -m gnome_theme_manager.main status
/usr/bin/python3 -m gnome_theme_manager.main --help
```

> **Note:** On Ubuntu/Debian, use `/usr/bin/python3` rather than an isolated `.venv` unless you created the virtualenv with `--system-site-packages`, because `gi` (PyGObject) is installed at the system level.

---

## Project Architecture

```text
gnomeThemeManager/
├── data/
│   ├── icons/hicolor/scalable/apps/
│   │   └── io.github.gnome_theme_manager.svg   # Scalable application icon
│   └── io.github.gnome_theme_manager.desktop   # Freedesktop desktop entry
├── gnome_theme_manager/
│   ├── __init__.py          # Package metadata (__version__, APP_ID, APP_NAME)
│   ├── main.py              # Entry point: routes to CLI or GTK4 GUI
│   ├── cli.py               # One-command CLI (`gtm` / `gnome-theme-manager`)
│   ├── core/                # Desktop & filesystem backend (no GTK UI imports)
│   │   ├── detector.py      # Archive extraction & smart asset detection
│   │   ├── extensions.py    # GNOME Shell extensions CLI & extensions.gnome.org
│   │   ├── gsettings.py     # Safe gsettings wrapper (appearance, Shell, Dock)
│   │   ├── installer.py     # Install/uninstall, GTK4 override, Flatpak, symlinks
│   │   ├── profiles.py      # Save/apply/restore/import/export JSON profiles
│   │   └── scanner.py       # Scan user & system themes, icons, fonts, wallpapers
│   └── ui/                  # GTK4 + Libadwaita frontend
│       ├── app.py           # Adw.Application wrapper
│       ├── window.py        # Main window, ViewStack, responsive Breakpoint
│       ├── utils.py         # Shared UI helpers (e.g., Pango markup escaping)
│       └── pages/           # One module per tab
│           ├── dashboard.py      # Install hub, defaults, Dock, compatibility
│           ├── themes.py         # GTK3, GTK4/Libadwaita, GNOME Shell browser
│           ├── icons_cursors.py  # Icon packs, cursor packs, cursor size
│           ├── fonts_walls.py    # Typography, scaling, user/system wallpapers
│           ├── extensions.py     # Curated & installed GNOME extensions
│           └── profiles.py       # User/System defaults & custom profiles
├── tests/                   # Standard-library unittest suite
│   ├── test_detector.py
│   └── test_installer_and_profiles.py
├── install.sh               # User-local launcher & desktop integration installer
└── pyproject.toml           # Project metadata & console script entry points
```

Keep a clean separation between `core/` and `ui/`: backend logic belongs in `gnome_theme_manager/core/` so both the GUI and CLI (`gtm`) reuse it consistently and unit tests can run headless without GTK.

---

## Coding Guidelines

- **Zero third-party Python dependencies**: Stick to Python's standard library + system `gi` (`Gtk 4.0`, `Adw 1`, `Gio`, `GLib`).
- **Markup safety**: Never embed raw `&amp;` inside `core/` data or `Gtk.Button(label=...)`. Escape dynamic text passed to Pango-markup widgets (like `Adw.ActionRow` titles/subtitles) with `esc()` from `gnome_theme_manager.ui.utils`.
- **Safe archive & path handling**:
  - Always validate archive member paths against path traversal, absolute paths, null bytes, and symlinks (`detector.py`).
  - Always validate destination asset names and restrict deletion to user-owned directories (`installer.py`).
  - Clean up temporary extraction directories (`DetectionSession.cleanup()`).
- **Non-blocking UI**: Run slow operations (archive extraction, downloads from `extensions.gnome.org`) on background threads and update widgets via `GLib.idle_add()`.
- **Fail safely**: Revert toggle switches on error, confirm destructive deletions, and add/update tests for bug fixes.

---

## Testing & Verification

Run the unit tests, bytecode compilation check, and UI module import smoke test before opening a pull request:

```bash
# Run unit tests
python3 -m unittest discover -s tests -v

# Check syntax across all modules
python3 -m compileall -q gnome_theme_manager

# Verify UI modules import cleanly
/usr/bin/python3 -c "import gnome_theme_manager.ui.window, gnome_theme_manager.ui.pages.dashboard, gnome_theme_manager.ui.pages.themes, gnome_theme_manager.ui.pages.icons_cursors, gnome_theme_manager.ui.pages.fonts_walls, gnome_theme_manager.ui.pages.extensions, gnome_theme_manager.ui.pages.profiles; print('OK')"
```

When testing manually, verify both:
- GUI flows (Install preview & apply, Themes, Icons & Cursors, Fonts & Walls, Extensions, Profiles, narrow window layout).
- CLI flows (`gtm status`, `gtm list themes`, `gtm install <path> --no-apply`, `gtm reset-user`, etc.).

---

## Testing on Other Linux Distributions

This project is currently tested on **Ubuntu 26.04.1 LTS (GNOME Shell 50.1)**. If you test it on another GNOME-based distro (e.g., Fedora, Debian, Arch, Pop!_OS, openSUSE, Manjaro), please open an issue or PR with:

- Distribution name and version
- GNOME Shell version (`gnome-shell --version`)
- Python version (`python3 --version`)
- Whether GTK4/Libadwaita, Shell themes, Icons/Cursors, Flatpak overrides, and Extensions worked as expected (and note if Ubuntu Dock controls were cleanly hidden)

---

## Submitting a Pull Request

1. Fork the repository and create a branch from `main` (e.g., `fix/flatpak-parser` or `feat/font-picker`).
2. Keep changes focused and small; include unit tests for any new core logic or bug fix.
3. Run the verification commands above.
4. Write clear, short commit messages summarizing the change.
5. Open a pull request describing **what changed**, **why**, and **how you tested it**.

---

## Reporting Bugs

When filing a bug report, include:
- Distro, GNOME Shell version, and Python version
- Exact steps to reproduce (or the `gtm` command you ran)
- Error message / terminal output when launching `/usr/bin/python3 -m gnome_theme_manager.main`
- Archive format or theme name if the issue happened during installation
