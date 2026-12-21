# GNOME Theme Manager

**Version:** `2026.0.200` | **License:** [MIT](LICENSE)

An all-in-one **GTK4 + Libadwaita** desktop app and one-command CLI (`gtm` / `gnome-theme-manager`) for **Ubuntu and GNOME** desktops. Drop any downloaded theme archive, icon pack, cursor pack, font, or wallpaper in one place—without manually creating `~/.themes`, `~/.icons`, or symlinking `~/.config/gtk-4.0`.

![GNOME Theme Manager — Install Tab](assets/install-tab.png)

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
- **Responsive Libadwaita UI**: Adapts to narrow windows with an `Adw.Breakpoint` that reveals the bottom `ViewSwitcherBar` and collapses the header bar title cleanly.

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

### 1. Clone or Download the Repository

```bash
git clone https://github.com/vikalp1817243/gnomeThemeManager.git
cd gnomeThemeManager
```

### 2. Run the Installer

```bash
chmod +x install.sh
./install.sh
```

What `./install.sh` does:
1. Creates launcher scripts `~/.local/bin/gnome-theme-manager` and `~/.local/bin/gtm` pointing at `/usr/bin/python3` and this repository.
2. Installs the desktop entry (`~/.local/share/applications/io.github.gnome_theme_manager.desktop`) and app icon (scalable SVG + generated 128×128 PNG under `~/.local/share/icons/hicolor/`) so **GNOME Theme Manager** appears in your App Grid and Dock.
3. Updates the desktop database and GTK icon cache.
4. Automatically captures your current desktop setup as **User Default** (if not already saved).

### 3. Add `~/.local/bin` to Your `PATH` (If Needed)

If running `gtm` in a new terminal says `command not found`, add `~/.local/bin` to your shell config (`~/.bashrc` or `~/.zshrc`):

```bash
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
source ~/.bashrc
```

Verify installation:

```bash
gtm --version
# GNOME Theme Manager 2026.0.200
```

### Running Without Installing

You can run directly from the repository folder (use system `/usr/bin/python3` so PyGObject is available):

```bash
/usr/bin/python3 -m gnome_theme_manager.main
```

---

## How to Use (GUI)

Open **GNOME Theme Manager** from your App Grid or run `gnome-theme-manager` in a terminal.

### 1. **Install** Tab
- **Install a Theme, Icon Pack, Cursor, Font, or Wallpaper**:
  1. Download an archive or asset from one of the links under **Where to Download Themes, Icons, Cursors & Fonts** (*GNOME-Look.org*, *Pling*, *Google Fonts*, *Nerd Fonts*, *GNOME Extensions*).
  2. Drag & drop the downloaded file/folder onto the drop zone, or use **Browse File** / **Browse Folder** / paste the path and click **Preview & Install**.
  3. Review the preview dialog showing **where** each item will be installed and **which parts of GNOME/Ubuntu** will change, then click **Install & Apply** (or disable **Apply Automatically After Install** to only add it to your library).
  4. Toggle **Install for All Users (`/usr/share`)** if you want a system-wide installation (prompts via `pkexec`).
- **What Your Desktop Is Currently Using**:
  - Change **Light / Dark Mode** (`default`, `prefer-dark`, `prefer-light`) and **Accent Color**.
  - Inspect active GTK3, Shell, Icon, and Cursor themes at a glance.
  - Click **Save Profile** to save a timestamped backup snapshot (`Backup YYYY-MM-DD HH-MM-SS`).
- **Restore Defaults**:
  - Click **Restore** on **User Default** to return to your pre-existing customized setup, or **Update** to save your current look as the new User Default.
  - Click **Reset to Ubuntu** to return to stock Ubuntu Yaru (or GNOME defaults).
- **Ubuntu Dock & Advanced Compatibility**:
  - Change Dock Position, Full-Length Panel Mode, Auto-Hide, and Icon Size (automatically hidden when `dash-to-dock` is unavailable).
  - Toggle **Allow Flatpak Apps to Use Custom Themes**.
  - Click **Sync Now** to symlink user themes/icons into `~/.themes` and `~/.icons`.
  - Enable or install the **User Themes Extension** directly if needed for GNOME Shell theming.

### 2. **Themes** Tab
- Displays **Currently Applied Themes** (GTK3, GNOME Shell, GTK4/Libadwaita) at the top.
- Search installed themes and browse **User-Installed** vs. **System / Built-in** sections separately.
- Click **Apply** to apply a theme across all parts it supports, or open **`⋯`** to apply individually to:
  - *Classic Apps (GTK3) Only*
  - *Top Bar & Dock (Shell) Only*
  - *Modern Apps (GTK4/Libadwaita) Only*
  - *Uninstall Theme* (prompts for confirmation; clears active GTK4 override and dangling legacy symlinks)

![Themes Tab](assets/themes-tab.png)

### 3. **Icons & Cursors** Tab
- Displays active Icon Theme, Cursor Theme, and **Cursor Size (px)** (16px–96px).
- Shows folder icon previews next to each icon pack, separated into **User-Installed** and **System / Built-in** sections.
- Prompts for confirmation before uninstalling user icon or cursor packs; clears `~/.icons/default/index.theme` if it was managed by GTM and pointed at the removed cursor pack.

![Icons & Cursors Tab](assets/icons-cursors-tab.png)

### 4. **Fonts & Walls** Tab
- Configure **Interface Font**, **Document Font**, **Monospace Font**, and **Text Scaling Factor** (0.75–2.00).
- Manage/remove custom user font packs in `~/.local/share/fonts` (runs `fc-cache -f` automatically).
- Preview and apply **User-Installed** (`~/.local/share/backgrounds`) vs. **System** (`/usr/share/backgrounds`) wallpapers to both light and dark modes.

![Fonts & Walls Tab](assets/fonts-walls-tab.png)

### 5. **Extensions** Tab
- Install curated theming extensions directly from `extensions.gnome.org` (with GNOME Shell version detection and a 50 MiB download safety limit).
- Toggle any installed extension on/off (automatically reverts the switch if `gnome-extensions` fails).
- Click the gear icon on enabled extensions to open their preferences window, or the external-link icon to view them on `extensions.gnome.org`.

![Extensions Tab](assets/extensions-tab.png)

### 6. **Profiles** Tab
- Restore **User Default** or **System Default (Stock Ubuntu Yaru)**.
- Save named snapshots of your full setup, apply saved profiles (missing themes/wallpapers are skipped safely with status notes), or export/import profiles as `.json`.

![Profiles Tab](assets/profiles-tab.png)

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

To remove the launchers, desktop entry, and app icon (without deleting your installed themes, icons, fonts, wallpapers, or profiles):

```bash
rm -f ~/.local/bin/gnome-theme-manager ~/.local/bin/gtm \
      ~/.local/share/applications/io.github.gnome_theme_manager.desktop \
      ~/.local/share/icons/hicolor/scalable/apps/io.github.gnome_theme_manager.svg \
      ~/.local/share/icons/hicolor/128x128/apps/io.github.gnome_theme_manager.png
```

---

## License

This project is licensed under the **MIT License** — see [LICENSE](LICENSE) for details.
