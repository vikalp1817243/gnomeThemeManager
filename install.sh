#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_ID="io.github.gnome_theme_manager"
BIN_DIR="$HOME/.local/bin"
APP_DIR="$HOME/.local/share/applications"
HICOLOR_DIR="$HOME/.local/share/icons/hicolor"
SCALABLE_DIR="$HICOLOR_DIR/scalable/apps"
PNG_DIR="$HICOLOR_DIR/128x128/apps"

echo "Installing GNOME Theme Manager..."

mkdir -p "$BIN_DIR" "$APP_DIR" "$SCALABLE_DIR" "$PNG_DIR"

# Create lightweight launcher scripts using system python3 (has PyGObject/GTK4/Adw)
cat > "$BIN_DIR/gnome-theme-manager" <<EOF
#!/usr/bin/env bash
export PYTHONPATH="$SCRIPT_DIR\${PYTHONPATH:+:\$PYTHONPATH}"
exec /usr/bin/python3 -m gnome_theme_manager.main "\$@"
EOF
chmod +x "$BIN_DIR/gnome-theme-manager"

ln -sf "$BIN_DIR/gnome-theme-manager" "$BIN_DIR/gtm"

# Remove legacy desktop/icon files from earlier install if present
rm -f "$APP_DIR/gnome-theme-manager.desktop" "$SCALABLE_DIR/gnome-theme-manager.svg"

# Install desktop entry matching Wayland/GTK application_id (APP_ID)
cp "$SCRIPT_DIR/data/$APP_ID.desktop" "$APP_DIR/$APP_ID.desktop"
sed -i "s|^Exec=gnome-theme-manager|Exec=$BIN_DIR/gnome-theme-manager|" "$APP_DIR/$APP_ID.desktop"

# Install scalable SVG + 128x128 PNG icon matching APP_ID
SVG_SRC="$SCRIPT_DIR/data/icons/hicolor/scalable/apps/$APP_ID.svg"
cp "$SVG_SRC" "$SCALABLE_DIR/$APP_ID.svg"

/usr/bin/python3 - "$SVG_SRC" "$PNG_DIR/$APP_ID.png" <<'PYEOF' 2>/dev/null || true
import sys, gi
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf
pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(sys.argv[1], 128, 128, True)
pb.savev(sys.argv[2], "png", [], [])
PYEOF

if [[ ! -f "$HICOLOR_DIR/index.theme" && -f "/usr/share/icons/hicolor/index.theme" ]]; then
  cp "/usr/share/icons/hicolor/index.theme" "$HICOLOR_DIR/index.theme"
fi

update-desktop-database "$APP_DIR" 2>/dev/null || true
gtk-update-icon-cache -f -t "$HICOLOR_DIR" 2>/dev/null || true

# Auto-capture the user's existing customized setup as 'User Default' on first install
"$BIN_DIR/gtm" reset-user --init || true

echo ""
echo "Done! Launch from your Ubuntu App Grid ('GNOME Theme Manager') or run:"
echo "  $BIN_DIR/gnome-theme-manager   (opens GUI)"
echo "  gtm --help                     (one-command CLI)"

if [[ ":$PATH:" != *":$BIN_DIR:"* ]]; then
  echo ""
  echo "Note: Add $BIN_DIR to your PATH if 'gtm' is not found in a new terminal:"
  echo "  export PATH=\"\$HOME/.local/bin:\$PATH\""
fi
