#!/usr/bin/env bash
set -euo pipefail

APP_ID="io.github.gnome_theme_manager"
APP_NAME="GNOME Theme Manager"

PREFIX="$HOME/.local"
CUSTOM_DATA_DIR=""
CUSTOM_BIN_DIR=""
PURGE=0

usage() {
  cat <<EOF
Usage: $(basename "$0") [OPTIONS]

Removes $APP_NAME launchers, installed package, desktop entry, and app icons.
By default, your installed themes, icons, cursors, fonts, wallpapers, and saved
profiles are preserved.

Options:
  --prefix DIR       Uninstall from DIR (default: ~/.local)
  --bin-dir DIR      Override launcher directory (default: <prefix>/bin)
  --data-dir DIR     Override share/data directory (default: \$XDG_DATA_HOME or <prefix>/share)
  --purge            Also remove saved settings & profiles (~/.config/gnome-theme-manager)
  -h, --help         Show this help message and exit
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --prefix)
      [[ $# -ge 2 ]] || { echo "Error: --prefix requires a directory." >&2; exit 2; }
      PREFIX="$2"
      shift 2
      ;;
    --bin-dir)
      [[ $# -ge 2 ]] || { echo "Error: --bin-dir requires a directory." >&2; exit 2; }
      CUSTOM_BIN_DIR="$2"
      shift 2
      ;;
    --data-dir)
      [[ $# -ge 2 ]] || { echo "Error: --data-dir requires a directory." >&2; exit 2; }
      CUSTOM_DATA_DIR="$2"
      shift 2
      ;;
    --purge)
      PURGE=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Error: Unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

PREFIX="${PREFIX%/}"
[[ -n "$PREFIX" ]] || PREFIX="/"
BIN_DIR="${CUSTOM_BIN_DIR:-$PREFIX/bin}"
BIN_DIR="${BIN_DIR%/}"
if [[ -n "$CUSTOM_DATA_DIR" ]]; then
  DATA_DIR="${CUSTOM_DATA_DIR%/}"
elif [[ "$PREFIX" == "$HOME/.local" && -n "${XDG_DATA_HOME:-}" ]]; then
  DATA_DIR="${XDG_DATA_HOME%/}"
else
  DATA_DIR="$PREFIX/share"
fi

APP_ROOT="$DATA_DIR/gnome-theme-manager"
APP_DIR="$DATA_DIR/applications"
HICOLOR_DIR="$DATA_DIR/icons/hicolor"
MANIFEST_FILE="$APP_ROOT/install-manifest.txt"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/gnome-theme-manager"

REMOVED=0

remove_file() {
  local target="$1"
  if [[ -f "$target" || -L "$target" ]]; then
    rm -f "$target"
    echo "  Removed: $target"
    REMOVED=$((REMOVED + 1))
  fi
}

echo "Uninstalling $APP_NAME..."

# 1. Remove every file listed in the install manifest (if present)
if [[ -f "$MANIFEST_FILE" ]]; then
  while IFS= read -r entry; do
    [[ -n "$entry" ]] || continue
    # Skip uninstall.sh until the end
    [[ "$entry" == "$APP_ROOT/uninstall.sh" ]] && continue
    remove_file "$entry"
  done < "$MANIFEST_FILE"
fi

# 2. Also remove known paths (covers older pre-2026.2 installs without a manifest)
remove_file "$BIN_DIR/gnome-theme-manager"
remove_file "$BIN_DIR/gtm"
remove_file "$APP_DIR/$APP_ID.desktop"
remove_file "$APP_DIR/gnome-theme-manager.desktop"
remove_file "$HICOLOR_DIR/scalable/apps/$APP_ID.svg"
remove_file "$HICOLOR_DIR/scalable/apps/gnome-theme-manager.svg"
remove_file "$HICOLOR_DIR/128x128/apps/$APP_ID.png"

if [[ -d "$HICOLOR_DIR/scalable/actions" ]]; then
  for svg_file in "$HICOLOR_DIR/scalable/actions"/gtm-*.svg; do
    [[ -f "$svg_file" || -L "$svg_file" ]] || continue
    remove_file "$svg_file"
  done
fi

# 3. Remove installed application directory (package, manifest, version, self-copy of uninstall.sh)
if [[ -d "$APP_ROOT" ]]; then
  rm -rf "$APP_ROOT"
  echo "  Removed: $APP_ROOT"
  REMOVED=$((REMOVED + 1))
fi

# 4. Refresh desktop & icon caches when tools and directories exist
if [[ -d "$APP_DIR" ]] && command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$APP_DIR"
fi

if [[ -d "$HICOLOR_DIR" && -f "$HICOLOR_DIR/index.theme" ]] && command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -f -t "$HICOLOR_DIR"
fi

# 5. Optional --purge removes config/profiles (NEVER removes user themes/icons/fonts/wallpapers)
if [[ $PURGE -eq 1 && -d "$CONFIG_DIR" ]]; then
  rm -rf "$CONFIG_DIR"
  echo "  Purged config & profiles: $CONFIG_DIR"
  REMOVED=$((REMOVED + 1))
fi

echo ""
if [[ $REMOVED -eq 0 ]]; then
  echo "Nothing to remove — $APP_NAME does not appear to be installed under $PREFIX."
else
  echo "Uninstalled $APP_NAME ($REMOVED item(s) removed)."
fi
if [[ $PURGE -eq 0 && -d "$CONFIG_DIR" ]]; then
  echo "Preserved saved settings & profiles at: $CONFIG_DIR (re-run with --purge to remove)"
fi
echo "Your installed themes, icons, cursors, fonts, and wallpapers were left untouched."
