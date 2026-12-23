# GNOME Theme Manager

**Version:** `2026.2.200` | **License:** [MIT](LICENSE) | [Installation Guide](#installation-guide)

> **Note:** This is a **vibe-coded** app built iteratively with AI assistance and tested on Ubuntu 26.04.1 LTS.

An all-in-one **GTK4 + Libadwaita** desktop app and one-command CLI (`gtm` / `gnome-theme-manager`) for **Ubuntu and GNOME** desktops. Drop any downloaded theme archive, icon pack, cursor pack, font, or wallpaper in one place—without manually creating `~/.themes`, `~/.icons`, or symlinking `~/.config/gtk-4.0`.

![GNOME Theme Manager — Overview & Installer](assets/overview-tab.png)

---

## Distro Compatibility

| Distribution | Status | Notes |
| :--- | :--- | :--- |
| **Ubuntu 26.04.1 LTS (Resolute Raccoon)** | **Tested & Supported** | Primary development & test environment (GNOME Shell 50.1, Python 3.14.4). Full support including Ubuntu Dock (`dash-to-dock`) controls and stock Yaru reset. |
| **Ubuntu (other recent LTS / interim releases)** | **Expected to Work (Untested)** | Uses standard `gsettings`, GTK4/Libadwaita, and `dash-to-dock` schemas. |
| **Fedora Workstation (GNOME)** | **Expected to Work (Untested)** | Any Linux distro running GNOME should work; Ubuntu Dock controls auto-hide if `dash-to-dock` is absent. `reset-ubuntu` falls back to upstream GNOME defaults if Yaru is not installed. |
| **Debian (GNOME)** | **Expected to Work (Untested)** | Same standard GNOME stack; verify `python3-gi`, `gir1.2-gtk-4.0`, and `gir1.2-adw-1` are installed. |
| **Arch Linux / Manjaro (GNOME)** | **Expected to Work (Untested)** | Requires Python PyGObject + GTK4 + Libadwaita system packages (`python-gobject`, `gtk4`, `libadwaita`). |
| **Pop!_OS / openSUSE / Other GNOME distros** | **Expected to Work (Untested)** | Works on any Linux distribution using GNOME Shell, `gsettings`, and standard XDG user directories. |

> **Help expand this table!** If you test GNOME Theme Manager on another distro, please see [CONTRIBUTING.md](CONTRIBUTING.md#testing-on-other-linux-distributions) and share your results.

---

## Key Features

- **One-Step Drag & Drop / Path Installer**: Accepts `.zip`, `.tar.gz`, `.tgz`, `.tar.xz`, `.txz`, `.tar.bz2`, `.tbz2`, `.tar.zst`, `.tar`, `.7z`, extracted folders, `.ttf`/`.otf`/`.ttc` fonts, and `.png`/`.jpg`/`.jpeg`/`.webp` wallpapers.
- **Safe Single-Pass Preview & Install**: Extracts once into a temporary directory, validates against path traversal, symlinks, null bytes, and oversized archives (1 GiB safety guard across `.tar`, `.tar.zst`, `.zip`, and `.7z`), previews **what will be installed and which desktop parts will change**, then installs directly from that session.
- **Complete GNOME / Ubuntu Desktop Support**:
  - **GTK4 / Libadwaita Override**: Links `gtk-4.0` assets (`gtk.css`, `gtk-dark.css`, `assets`) into `~/.config/gtk-4.0` (backing up any existing files first) so modern apps (Files, Settings, Text Editor) match your theme.
  - **XWayland / Snap / Electron Cursor Fix**: Keeps `~/.icons/default/index.theme` (`Inherits=...`) in sync when switching cursor themes, and cleans it up if you uninstall that active cursor pack.
  - **Flatpak App Theme Access**: One-click `flatpak override --user` toggle so Flatpak apps can read `~/.local/share/themes`, `~/.local/share/icons`, `~/.themes`, and `~/.icons`.
  - **Legacy App Symlinks**: Sync `~/.local/share` themes and icons into `~/.themes` and `~/.icons` for older GTK and Snap apps; uninstalling removes dangling symlinks left behind.
  - **Ubuntu Dock Controls**: Adjust dock position (Left/Bottom/Right/Top), full-length panel mode, auto-hide, and icon size directly when `org.gnome.shell.extensions.dash-to-dock` is available.
- **Separated User vs. System Libraries**: Shows **Currently Applied** items at the top of each tab and separates **User-Installed** (`~/.local/share/...`) from **System / Built-in** (`/usr/share/...`), with confirmation dialogs before deleting user items.
- **Dual Default Restore**:
  - **User Default (Auto-Captured)**: Automatically snapshots your pre-existing customized setup on install / first launch so you can always revert back to it.
  - **System Default (Stock Ubuntu Yaru)**: One-click reset back to stock Ubuntu Yaru (or upstream GNOME defaults if Yaru isn't installed) without deleting your saved **User Default** or downloaded themes.
- **Curated GNOME Extensions**: Recommended theming extensions (*User Themes*, *Blur my Shell*, *Dash to Dock*, *Open Bar*, *Just Perfection*, *Rounded Window Corners Reborn*, *Burn My Windows*, *Compiz Alike Magic Lamp Effect*) with one-click install from `extensions.gnome.org`, live enable/disable switches (auto-reverted on error), and extension preferences launcher.
- **Desktop Profiles**: Save timestamped backups or named snapshots, switch, export, and import complete setups (GTK, Shell, Libadwaita, Icons, Cursors, Fonts, Color Scheme, Accent Color, Wallpaper) as JSON.
- **Obsidian UI & Collapsible Icon Rail**: Ships with a custom **Obsidian** dark theme by default (switchable live to **Dark**, **Light**, or **System** in **Profiles → App Appearance**). The sidebar starts as a compact icon rail in windowed mode, auto-expands when maximized/fullscreen, and toggles anytime by clicking the app icon or menu button.

---

## Requirements

- **OS**: Linux with GNOME Shell (tested on Ubuntu 26.04.1 LTS / GNOME Shell 50.1)
- **Required System Packages** (pre-installed on standard Ubuntu Desktop):
  - `python3` (3.10+; tested on 3.14.4)
  - `python3-gi` with `Gtk 4.0` and `Adw 1` (`gir1.2-gtk-4.0`, `gir1.2-adw-1`)
  - `gsettings` (`libglib2.0-bin`)
  - `gnome-extensions` (`gnome-shell`)
  - `fontconfig` (`fc-list`, `fc-cache`) for font discovery and cache refreshes
- **Optional System Packages**:
  - `zstd` (for `.tar.zst` archives)
  - `p7zip-full` / `7z` (for `.7z` archives)
  - `flatpak` (for Flatpak theme override controls)
  - `pkexec` (`polkit`) (for installing system-wide to `/usr/share` via `--system`)

No `pip` or third-party Python packages are required.

---

## Installation Guide

### Option A — Debian / Ubuntu Package (`.deb`)

Download `gnome-theme-manager_<version>_all.deb` from GitHub Releases (or build it locally with `python3 scripts/build_release.py`) and install:

```bash
sudo apt install ./gnome-theme-manager_*.deb
```

### Option B — Standalone User Install (`install.sh`, No Root Needed)

Clone the repository or extract a release tarball (`gnome-theme-manager-<version>.tar.gz`), then run:

```bash
git clone https://github.com/vikalp1817243/gnomeThemeManager.git
cd gnomeThemeManager
chmod +x install.sh
./install.sh
```

What `./install.sh` does:
1. Validates required system packages (`python3`, `python3-gi`, `gir1.2-gtk-4.0`, `gir1.2-adw-1`, `gir1.2-gdkpixbuf-2.0`).
2. Copies the Python package into a **self-contained user-owned directory** (`~/.local/share/gnome-theme-manager/app/`), completely independent of the git clone — you can safely move or delete the cloned folder afterward.
3. Installs the app icon (scalable SVG + generated 128×128 PNG), all 16 bundled symbolic action SVGs, and the `.desktop` entry under `~/.local/share/`.
4. Creates launchers `~/.local/bin/gnome-theme-manager` and `~/.local/bin/gtm` pointing only at the installed copy, saves a copy of `uninstall.sh` inside `~/.local/share/gnome-theme-manager/uninstall.sh`, verifies `gtm --version`, and rolls back automatically on failure.
5. Refreshes desktop and icon caches (when tools are installed) and auto-captures **User Default** if an active D-Bus/`gsettings` session is present.

### Add `~/.local/bin` to Your `PATH` (If Needed)

If running `gtm` in a new terminal says `command not found`, add `~/.local/bin` to your shell config (`~/.bashrc` or `~/.zshrc`):

```bash
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
source ~/.bashrc
```

Verify installation:

```bash
gtm --version
# GNOME Theme Manager 2026.2.200
```

### Upgrading

- **From GitHub Releases:**
  ```bash
  ./install.sh --from-github
  ```
  (Downloads the latest release tarball, verifies `SHA256SUMS.txt` when present, swaps cleanly, removes stale files from older versions, and rolls back on failure.)
- **From a local clone or extracted tarball:**
  ```bash
  git pull
  ./install.sh
  ```
- **If installed via `.deb`:**
  ```bash
  sudo apt install ./gnome-theme-manager_<new-version>_all.deb
  ```

### Building Release Artifacts

Build the standalone `.tar.gz`, Ubuntu/Debian `.deb`, optional `.whl`, and `SHA256SUMS.txt` into `dist/`:

```bash
python3 scripts/build_release.py
```

See [packaging/README.md](packaging/README.md) for distribution options, including the starter Flatpak manifest and AppImage trade-offs.

### Running Without Installing

You can run directly from the repository folder (use system `/usr/bin/python3` so PyGObject is available):

```bash
/usr/bin/python3 -m gnome_theme_manager.main
```

---

## How to Use (GUI)

Open **GNOME Theme Manager** from your App Grid or run `gnome-theme-manager` in a terminal.

### 1. **Overview & Installer**
- **Current Desktop Setup**: Switch **Light / Dark Mode** (`default`, `prefer-dark`, `prefer-light`) and **Accent Color**, inspect active **Window** and **Shell & Dock** mini-swatches, or click **Save Current Profile** for a timestamped backup.
- **Install Components**:
  1. Download an archive or asset from one of the links under **Where to Download Assets** (*GNOME-Look.org*, *Pling*, *Google Fonts*, *Nerd Fonts*, *GNOME Extensions*).
  2. Drag & drop the downloaded file/folder onto the drop zone, click **Choose File...** / **Choose Folder...**, or expand **Or paste a local archive / folder path**.
  3. Review the preview dialog showing **where** each item will be permanently copied and **which parts of GNOME/Ubuntu** will change, then click **Install & Apply** (or toggle off **Apply automatically after install**). Original downloads can be safely deleted afterward.
  4. Toggle **Install for all users (requires admin)** for a system-wide `/usr/share` installation (prompts via `pkexec`).
- **Ubuntu Dock & Advanced Compatibility** *(below the fold)*:
  - Adjust Dock Position, Full-Length Panel Mode, Auto-Hide, and Icon Size (automatically hidden when `dash-to-dock` is unavailable).
  - Reset **GTK4 / Libadwaita** overrides, toggle **Allow Flatpak Apps to Use Custom Themes**, sync legacy `~/.themes` / `~/.icons` symlinks, or install/enable **User Themes**.

### 2. **Themes**
- Filter by **All**, **User Installed**, **System**, **GTK3**, **GTK4**, or **Shell**, search by name, and open `~/.local/share/themes` directly with **Open Folder**.
- Displays **Currently Applied** (GTK3, GTK4/Libadwaita, GNOME Shell) with live color swatches extracted from each theme.
- Click **Apply** to apply across all supported parts, or open **`⋮`** to apply individually to GTK3, Shell, GTK4/Libadwaita, or **Uninstall Theme** (prompts for confirmation and cleans up active overrides/symlinks).

![Themes Tab](assets/themes-tab.png)

### 3. **Icons & Cursors**
- Filter by **All**, **Icon Themes**, **Cursors**, **User Installed**, or **System**.
- Shows a 4-icon preview strip for the active icon pack alongside a live **Xcursor** pointer preview and **Size (px)** slider (16px–96px).
- Prompts for confirmation before uninstalling user icon or cursor packs; cleans up GTM-managed `~/.icons/default/index.theme` entries automatically.

![Icons & Cursors Tab](assets/icons-cursors-tab.png)

### 4. **Fonts & Typography**
- Filter by **All**, **System Fonts**, **User Installed**, **Monospace**, or **Variable Fonts**.
- Configure **Interface Font**, **Document Font**, and **Monospace Font** via `Gtk.FontDialog` with live `Aa Bb Cc 123` previews, and adjust **Text Scaling Factor** (0.75–2.00).
- Click **+ Install Font** to add `.ttf`/`.otf`/archives, inspect user font pack metadata (`fc-query`), or browse installed system font families.

![Fonts & Typography Tab](assets/fonts-tab.png)

### 5. **Wallpapers**
- Filter by **All**, **User Installed**, or **System**, search by name, and click **+ Add** to copy wallpapers permanently into `~/.local/share/backgrounds`.
- Displays the **Currently Applied** wallpaper banner at the top and a 3-column photo grid separated into **User-Installed** and **System / Built-in** sections. Click any tile to apply; click **`×`** on user wallpapers to remove.

![Wallpapers Tab](assets/wallpapers-tab.png)

### 6. **Extensions**
- Filter curated extensions by **All**, **Essential**, **Visual Polish**, **Layout & Dock**, or **Effects**.
- Install recommended theming extensions directly from `extensions.gnome.org` (with GNOME Shell version detection and a 50 MiB download safety limit), toggle any installed extension on/off, or open extension preferences.

![Extensions Tab](assets/extensions-tab.png)

### 7. **Profiles & Snapshots**
- Restore **User Default** (auto-captured on first launch) or **System Default (Stock Ubuntu Yaru)**.
- Click **+ Save Snapshot** or **Import (.json)** to store/load full setups (external wallpapers are copied into `~/.local/share/backgrounds` so snapshots survive deleted downloads).
- View the snapshot storage path (`~/.config/gnome-theme-manager/profiles`) and open it directly via **Open Folder**.
- Switch the app's own **Interface Theme** between **Obsidian** (default), **Dark**, **Light**, and **System**.

![Profiles & Snapshots Tab](assets/profiles-tab.png)

---

## How to Use (One-Command CLI: `gtm`)

### Status & Info

```bash
# Show version
gtm --version

# Check active themes, Libadwaita override, Dock, User Default, and Flatpak status
gtm status

# List installed assets
gtm list themes
gtm list icons
gtm list cursors
gtm list extensions
gtm list profiles
```

### Installing Assets

```bash
# Auto-detect, install, and apply any archive, folder, font, or wallpaper
gtm install ~/Downloads/WhiteSur-Dark.tar.xz

# Install to library without applying immediately
gtm install ~/Downloads/JetBrainsMono.zip --no-apply

# Install system-wide to /usr/share via pkexec
gtm install ~/Downloads/MyTheme.tar.xz --system
```

### Applying Themes & Settings

```bash
# Apply GTK, Shell, GTK4/Libadwaita, icons, and dark mode in one command
gtm apply --gtk WhiteSur-Dark --shell WhiteSur-Dark --gtk4 WhiteSur-Dark --icons WhiteSur-dark --scheme prefer-dark

# Set cursor theme and size
gtm apply --cursor Bibata-Modern-Ice --cursor-size 32

# Set wallpaper (both light and dark URIs)
gtm apply --wallpaper ~/Pictures/wallpaper.png
```

### Profiles & Defaults

```bash
# Save and apply full desktop profiles
gtm profile save "Work Setup"
gtm profile apply "Work Setup"

# Restore User Default (or initialize/update it)
gtm reset-user
gtm reset-user --init      # capture only if User Default doesn't exist yet
gtm reset-user --update    # overwrite User Default with current look

# Reset to stock Ubuntu Yaru / GNOME defaults
gtm reset-ubuntu
```

### Compatibility Helpers

```bash
# Grant or revoke Flatpak read-only access to user themes and icons
gtm flatpak-fix
gtm flatpak-fix --disable

# Symlink ~/.local/share themes/icons into ~/.themes and ~/.icons
gtm sync-legacy
```

---

## Supported Asset Formats & Storage Paths

### Supported Formats

| Asset Type | Formats | Detection Rules |
| :--- | :--- | :--- |
| **GTK / Shell Theme** | Folder or archive (`.zip`, `.tar.*`, `.tgz`, `.txz`, `.tbz2`, `.7z`) | Contains `gtk-3.0/`, `gtk-4.0/`, `gtk-2.0/`, `gnome-shell/`, or `[X-GNOME-Metatheme]` in `index.theme` |
| **Icon Theme** | Folder or archive | Contains `index.theme` with `[Icon Theme]` and non-empty `Directories` |
| **Cursor Theme** | Folder or archive | Contains `cursors/` directory or `cursor.theme` file |
| **Font** | `.ttf`, `.otf`, `.ttc`, folder, or archive | Individual font files or archive/folder containing font files |
| **Wallpaper** | `.png`, `.jpg`, `.jpeg`, `.webp`, folder, or archive | Individual image files or archive/folder containing image files |

### File Locations

| Data | Path |
| :--- | :--- |
| **User Themes** | `~/.local/share/themes` |
| **Legacy / Snap Theme Symlinks** | `~/.themes` |
| **User Icons & Cursors** | `~/.local/share/icons` |
| **Legacy / Snap Icon Symlinks** | `~/.icons` |
| **XWayland / Snap / Electron Cursor Fallback** | `~/.icons/default/index.theme` |
| **GTK4 / Libadwaita Override** | `~/.config/gtk-4.0/` (`*.gtm-backup` preserves pre-existing files) |
| **User Fonts** | `~/.local/share/fonts` |
| **User Wallpapers** | `~/.local/share/backgrounds` |
| **Saved Profiles & User Default** | `~/.config/gnome-theme-manager/profiles/` |
| **App Appearance & UI Settings** | `~/.config/gnome-theme-manager/settings.json` |
| **System Themes / Icons / Fonts** | `/usr/share/themes`, `/usr/share/icons`, `/usr/local/share/fonts` |

---

## Security & Safety

- **Archive Extraction Guards**: Rejects path traversal (`..`), absolute paths, null bytes, symlink entries (in `.zip` and `.7z`), and archives exceeding **1 GiB** uncompressed (`.tar`, `.tar.zst`, `.zip`, `.7z`).
- **Scoped Deletion**: `uninstall_user_path()` refuses to delete anything outside known user theme/icon/font/background directories.
- **GTK4 Override Backups**: Existing non-symlink files inside `~/.config/gtk-4.0/` are moved to `*.gtm-backup` before linking and restored when clearing the override.
- **Safe Extension Downloads**: Enforces HTTPS `extensions.gnome.org` download paths, URL-encodes query parameters, and caps extension zips at **50 MiB**.

---

## Troubleshooting

- **`gtm: command not found`**: Ensure `~/.local/bin` is in your `PATH` (see step 3 of the Installation Guide).
- **Top Bar / Shell theme doesn't apply**: Install and enable the **User Themes** extension from the **Extensions** tab (or the **Install** tab under *Advanced Desktop Compatibility*). Log out and back in if you just installed it on Wayland.
- **Modern apps (Files, Settings) still look default**: Make sure the theme includes a `gtk-4.0` directory and apply it via **Themes → Apply** (or `gtm apply --gtk4 <ThemeName>`).
- **Flatpak apps ignore your theme**: Enable **Allow Flatpak Apps to Use Custom Themes** (or run `gtm flatpak-fix`) and restart the Flatpak app.
- **Cursors look different in Electron / Snap / XWayland apps**: Re-apply your cursor theme so `~/.icons/default/index.theme` is synced, then restart the app.
- **`.tar.zst` or `.7z` extraction fails**: Install `zstd` or `p7zip-full` (`sudo apt install zstd p7zip-full` on Ubuntu/Debian).

---

## Development & Testing

```bash
# Run the unit test suite
python3 -m unittest discover -s tests -v

# Check bytecode compilation
python3 -m compileall -q gnome_theme_manager
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for architecture details, coding guidelines, and pull request instructions.

---

## Uninstall

- **Standalone install (`install.sh`)** — works even if you deleted the cloned repository:
  ```bash
  ~/.local/share/gnome-theme-manager/uninstall.sh
  ```
  (Add `--purge` to also remove `~/.config/gnome-theme-manager`; installed themes, icons, cursors, fonts, and wallpapers are never deleted.)
- **From a repository checkout or release tarball:**
  ```bash
  ./uninstall.sh
  ```
- **Debian / Ubuntu package (`.deb`):**
  ```bash
  sudo apt remove gnome-theme-manager
  ```

---

## License

This project is licensed under the **MIT License** — see [LICENSE](LICENSE) for details.
