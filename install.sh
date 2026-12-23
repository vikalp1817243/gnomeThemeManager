#!/usr/bin/env bash
set -euo pipefail

APP_ID="io.github.gnome_theme_manager"
APP_NAME="GNOME Theme Manager"
REPO_SLUG="vikalp1817243/gnomeThemeManager"
PYTHON_BIN="${PYTHON_BIN:-/usr/bin/python3}"

PREFIX="$HOME/.local"
FROM_GITHUB=""
CUSTOM_DATA_DIR=""
CUSTOM_BIN_DIR=""

usage() {
  cat <<EOF
Usage: $(basename "$0") [OPTIONS]

Installs or upgrades $APP_NAME into a self-contained user-owned directory
so the cloned repository or extracted archive can be safely moved or deleted.

Options:
  --prefix DIR             Install under DIR (default: ~/.local)
  --bin-dir DIR            Override launcher directory (default: <prefix>/bin)
  --data-dir DIR           Override share/data directory (default: \$XDG_DATA_HOME or <prefix>/share)
  --from-github [TAG]      Download and install a GitHub release tarball (default: latest)
  -h, --help               Show this help message and exit

Upgrading:
  Re-run this script from an updated checkout/release tarball, or pass
  --from-github to fetch and install the latest GitHub release cleanly.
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
    --from-github)
      if [[ $# -ge 2 && "$2" != -* ]]; then
        FROM_GITHUB="$2"
        shift 2
      else
        FROM_GITHUB="latest"
        shift
      fi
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

# Resolve target directories (strip trailing slashes for reliable comparisons)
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

# Resolve absolute paths safely without requiring python yet
mkdir -p "$BIN_DIR" "$DATA_DIR"
BIN_DIR="$(cd "$BIN_DIR" && pwd)"
DATA_DIR="$(cd "$DATA_DIR" && pwd)"

if [[ ! -x "$PYTHON_BIN" ]]; then
  if command -v python3 >/dev/null 2>&1; then
    PYTHON_BIN="$(command -v python3)"
  else
    echo "Error: python3 was not found. Install it with: sudo apt install python3" >&2
    exit 1
  fi
fi

# Optional upgrade/install directly from GitHub Release tarball
if [[ -n "$FROM_GITHUB" ]]; then
  echo "Fetching $APP_NAME release ($FROM_GITHUB) from GitHub..."
  TMP_DL="$(mktemp -d "${TMPDIR:-/tmp}/gtm-release.XXXXXX")"
  trap 'rm -rf "$TMP_DL"' EXIT

  "$PYTHON_BIN" - "$REPO_SLUG" "$FROM_GITHUB" "$TMP_DL" <<'PYEOF'
import hashlib, json, sys, tarfile, urllib.request
from pathlib import Path

repo, tag, tmp_str = sys.argv[1], sys.argv[2], sys.argv[3]
tmp = Path(tmp_str)
api = f"https://api.github.com/repos/{repo}/releases/latest" if tag == "latest" else f"https://api.github.com/repos/{repo}/releases/tags/{tag}"
req = urllib.request.Request(api, headers={"User-Agent": "GNOME-Theme-Manager-Installer"})
with urllib.request.urlopen(req, timeout=20) as resp:
    if resp.status != 200:
        raise RuntimeError(f"GitHub API returned HTTP {resp.status}")
    release = json.loads(resp.read().decode("utf-8"))

assets = release.get("assets") or []
tar_asset = next((a for a in assets if a.get("name", "").endswith(".tar.gz")), None)
sums_asset = next((a for a in assets if a.get("name") == "SHA256SUMS.txt"), None)
if not tar_asset:
    raise RuntimeError(f"No .tar.gz release asset found for '{release.get('tag_name', tag)}'.")

tar_url = tar_asset["browser_download_url"]
tar_name = tar_asset["name"]
if not isinstance(tar_url, str) or not tar_url.startswith("https://"):
    raise RuntimeError(f"Refusing non-HTTPS release download URL: {tar_url!r}")
tar_path = tmp / tar_name
print(f"Downloading {tar_name}...")
MAX_BYTES = 50 * 1024 * 1024
dl_req = urllib.request.Request(tar_url, headers={"User-Agent": "GNOME-Theme-Manager-Installer"})
with urllib.request.urlopen(dl_req, timeout=30) as resp:
    payload = resp.read(MAX_BYTES + 1)
    if len(payload) > MAX_BYTES:
        raise RuntimeError("Release archive exceeds 50 MiB safety limit.")
    tar_path.write_bytes(payload)

if sums_asset:
    sums_url = sums_asset["browser_download_url"]
    if not isinstance(sums_url, str) or not sums_url.startswith("https://"):
        raise RuntimeError(f"Refusing non-HTTPS checksum URL: {sums_url!r}")
    sums_req = urllib.request.Request(sums_url, headers={"User-Agent": "GNOME-Theme-Manager-Installer"})
    with urllib.request.urlopen(sums_req, timeout=20) as resp:
        sums_text = resp.read(1024 * 1024).decode("utf-8")
    expected = None
    for line in sums_text.splitlines():
        parts = line.strip().split()
        if len(parts) == 2 and parts[1].lstrip("*") == tar_name:
            expected = parts[0].lower()
            break
    if expected is None:
        raise RuntimeError(f"Checksum entry for {tar_name} missing from SHA256SUMS.txt.")
    actual = hashlib.sha256(tar_path.read_bytes()).hexdigest().lower()
    if actual != expected:
        raise RuntimeError(f"Checksum mismatch for {tar_name}: expected {expected}, got {actual}.")
    print("SHA-256 checksum verified.")
else:
    print("Warning: SHA256SUMS.txt not present on this release; skipping checksum verification.", file=sys.stderr)

extract_dir = tmp / "extracted"
extract_dir.mkdir()
with tarfile.open(tar_path, "r:gz") as tf:
    tf.extractall(extract_dir, filter="data")

install_matches = sorted(extract_dir.rglob("install.sh"), key=lambda p: len(p.parts))
if not install_matches:
    raise RuntimeError("Downloaded archive does not contain install.sh.")
(tmp / "source_root").write_text(str(install_matches[0].parent), encoding="utf-8")
PYEOF

  SOURCE_ROOT="$(cat "$TMP_DL/source_root")"
  bash "$SOURCE_ROOT/install.sh" --bin-dir "$BIN_DIR" --data-dir "$DATA_DIR"
  exit $?
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Verify required source files exist
for req in \
  "$SCRIPT_DIR/gnome_theme_manager/__init__.py" \
  "$SCRIPT_DIR/data/$APP_ID.desktop" \
  "$SCRIPT_DIR/data/icons/hicolor/scalable/apps/$APP_ID.svg" \
  "$SCRIPT_DIR/uninstall.sh"; do
  if [[ ! -e "$req" ]]; then
    echo "Error: Required source file is missing: $req" >&2
    exit 1
  fi
done

# Verify required Python / GTK4 / Libadwaita / GdkPixbuf dependencies up front
echo "Checking system dependencies ($PYTHON_BIN)..."
"$PYTHON_BIN" - <<'PYEOF'
import sys
missing = []
try:
    import gi
except ImportError:
    print("Error: PyGObject (python3-gi) is missing.", file=sys.stderr)
    print("Install with: sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 gir1.2-gdkpixbuf-2.0", file=sys.stderr)
    sys.exit(1)

for ns, ver, pkg in (
    ("Gtk", "4.0", "gir1.2-gtk-4.0"),
    ("Adw", "1", "gir1.2-adw-1"),
    ("GdkPixbuf", "2.0", "gir1.2-gdkpixbuf-2.0"),
):
    try:
        gi.require_version(ns, ver)
        __import__(f"gi.repository.{ns}")
    except (ValueError, ImportError):
        missing.append(pkg)

if missing:
    print(f"Error: Missing required GObject introspection packages: {', '.join(missing)}", file=sys.stderr)
    print(f"Install with: sudo apt install {' '.join(missing)}", file=sys.stderr)
    sys.exit(1)
PYEOF

NEW_VERSION="$("$PYTHON_BIN" - "$SCRIPT_DIR/gnome_theme_manager/__init__.py" <<'PYEOF'
import re, sys
from pathlib import Path
text = Path(sys.argv[1]).read_text(encoding="utf-8")
m = re.search(r'__version__\s*=\s*"([^"]+)"', text)
if not m:
    raise SystemExit("Error: Could not read __version__ from __init__.py")
print(m.group(1))
PYEOF
)"

APP_ROOT="$DATA_DIR/gnome-theme-manager"
APP_PKG_DIR="$APP_ROOT/app"
APP_DIR="$DATA_DIR/applications"
HICOLOR_DIR="$DATA_DIR/icons/hicolor"
SCALABLE_APP_DIR="$HICOLOR_DIR/scalable/apps"
PNG_APP_DIR="$HICOLOR_DIR/128x128/apps"
SCALABLE_ACTIONS_DIR="$HICOLOR_DIR/scalable/actions"
MANIFEST_FILE="$APP_ROOT/install-manifest.txt"
VERSION_FILE="$APP_ROOT/version"

OLD_VERSION=""
if [[ -f "$VERSION_FILE" ]]; then
  OLD_VERSION="$(cat "$VERSION_FILE")"
  echo "Upgrading $APP_NAME: $OLD_VERSION -> $NEW_VERSION"
else
  echo "Installing $APP_NAME $NEW_VERSION..."
fi
echo "  Package:   $APP_PKG_DIR"
echo "  Launchers: $BIN_DIR/gnome-theme-manager, $BIN_DIR/gtm"
echo "  Data:      $DATA_DIR"

mkdir -p "$APP_ROOT" "$APP_DIR" "$SCALABLE_APP_DIR" "$PNG_APP_DIR" "$SCALABLE_ACTIONS_DIR"

STAGE_DIR="$(mktemp -d "$APP_ROOT/.staging.XXXXXX")"
BACKUP_DIR=""
NEW_MANIFEST="$STAGE_DIR/install-manifest.txt"
OLD_MANIFEST_COPY="$STAGE_DIR/old-manifest.txt"
INSTALLED_SWAP=0

if [[ -f "$MANIFEST_FILE" ]]; then
  cp "$MANIFEST_FILE" "$OLD_MANIFEST_COPY"
fi

cleanup_on_exit() {
  local rc=$?
  if [[ $rc -ne 0 && $INSTALLED_SWAP -eq 1 ]]; then
    echo "Installation failed — rolling back previous version..." >&2
    rm -rf "$APP_PKG_DIR"
    if [[ -n "$BACKUP_DIR" && -d "$BACKUP_DIR" ]]; then
      mv "$BACKUP_DIR" "$APP_PKG_DIR"
    fi
  fi
  if [[ -n "$BACKUP_DIR" && -d "$BACKUP_DIR" && $rc -eq 0 ]]; then
    rm -rf "$BACKUP_DIR"
  fi
  rm -rf "$STAGE_DIR"
  exit $rc
}
trap cleanup_on_exit EXIT

# 1. Stage Python package cleanly (no __pycache__, *.pyc, or repo symlink)
STAGE_APP="$STAGE_DIR/app"
mkdir -p "$STAGE_APP"
cp -R "$SCRIPT_DIR/gnome_theme_manager" "$STAGE_APP/gnome_theme_manager"
find "$STAGE_APP" -type d -name "__pycache__" -exec rm -rf {} +
find "$STAGE_APP" -type f \( -name "*.pyc" -o -name "*.pyo" \) -delete

# Pre-compile bytecode and verify staged copy BEFORE touching any live installed files
"$PYTHON_BIN" -m compileall -q "$STAGE_APP/gnome_theme_manager"
STAGE_VER="$(env -u PYTHONPATH PYTHONPATH="$STAGE_APP" "$PYTHON_BIN" -m gnome_theme_manager.main --version)"
if [[ "$STAGE_VER" != "$APP_NAME $NEW_VERSION" ]]; then
  echo "Error: Staged package verification failed (got: '$STAGE_VER', expected: '$APP_NAME $NEW_VERSION')." >&2
  exit 1
fi

# 2. Swap staged package into APP_PKG_DIR atomically (preserving backup for rollback)
if [[ -d "$APP_PKG_DIR" ]]; then
  BACKUP_DIR="$APP_ROOT/.backup.$$"
  rm -rf "$BACKUP_DIR"
  mv "$APP_PKG_DIR" "$BACKUP_DIR"
fi
mv "$STAGE_APP" "$APP_PKG_DIR"
INSTALLED_SWAP=1

# 3. Install icons (app icon SVG + PNG + all bundled symbolic action SVGs)
SVG_SRC="$SCRIPT_DIR/data/icons/hicolor/scalable/apps/$APP_ID.svg"
SVG_DST="$SCALABLE_APP_DIR/$APP_ID.svg"
PNG_DST="$PNG_APP_DIR/$APP_ID.png"

cp "$SVG_SRC" "$SVG_DST"
echo "$SVG_DST" >> "$NEW_MANIFEST"

"$PYTHON_BIN" - "$SVG_SRC" "$PNG_DST" <<'PYEOF'
import sys, gi
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf
pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(sys.argv[1], 128, 128, True)
if pb is None:
    raise RuntimeError(f"Failed to rasterize SVG icon: {sys.argv[1]}")
if not pb.savev(sys.argv[2], "png", [], []):
    raise RuntimeError(f"Failed to save PNG icon: {sys.argv[2]}")
PYEOF
echo "$PNG_DST" >> "$NEW_MANIFEST"

ACTIONS_SRC_DIR="$SCRIPT_DIR/data/icons/hicolor/scalable/actions"
if [[ -d "$ACTIONS_SRC_DIR" ]]; then
  for svg_file in "$ACTIONS_SRC_DIR"/gtm-*.svg; do
    [[ -f "$svg_file" ]] || continue
    dst_svg="$SCALABLE_ACTIONS_DIR/$(basename "$svg_file")"
    cp "$svg_file" "$dst_svg"
    echo "$dst_svg" >> "$NEW_MANIFEST"
  done
fi

if [[ ! -f "$HICOLOR_DIR/index.theme" && -f "/usr/share/icons/hicolor/index.theme" ]]; then
  cp "/usr/share/icons/hicolor/index.theme" "$HICOLOR_DIR/index.theme"
fi

# 4. Install desktop entry referencing the stable launcher path
DESKTOP_DST="$APP_DIR/$APP_ID.desktop"
"$PYTHON_BIN" - "$SCRIPT_DIR/data/$APP_ID.desktop" "$DESKTOP_DST" "$BIN_DIR/gnome-theme-manager" <<'PYEOF'
import sys
from pathlib import Path
src, dst, launcher = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
lines = src.read_text(encoding="utf-8").splitlines()
out = []
replaced = False
for line in lines:
    if line.startswith("Exec="):
        out.append(f"Exec={launcher}")
        replaced = True
    else:
        out.append(line)
if not replaced:
    raise RuntimeError(f"Desktop entry missing Exec= line: {src}")
dst.write_text("\n".join(out) + "\n", encoding="utf-8")
PYEOF
echo "$DESKTOP_DST" >> "$NEW_MANIFEST"

# 5. Install standalone launchers pointing ONLY at APP_PKG_DIR (zero repo dependency)
LAUNCHER_DST="$BIN_DIR/gnome-theme-manager"
GTM_LINK="$BIN_DIR/gtm"
cat > "$LAUNCHER_DST" <<EOF
#!/usr/bin/env bash
export PYTHONPATH="$APP_PKG_DIR\${PYTHONPATH:+:\$PYTHONPATH}"
export GTM_ICONS_DIR="$DATA_DIR/icons"
exec "$PYTHON_BIN" -m gnome_theme_manager.main "\$@"
EOF
chmod +x "$LAUNCHER_DST"
ln -sf "$LAUNCHER_DST" "$GTM_LINK"
echo "$LAUNCHER_DST" >> "$NEW_MANIFEST"
echo "$GTM_LINK" >> "$NEW_MANIFEST"

# 6. Copy uninstall.sh into APP_ROOT so users can uninstall even after deleting the clone
UNINSTALL_DST="$APP_ROOT/uninstall.sh"
cp "$SCRIPT_DIR/uninstall.sh" "$UNINSTALL_DST"
chmod +x "$UNINSTALL_DST"
echo "$UNINSTALL_DST" >> "$NEW_MANIFEST"

# 7. Verify the installed launcher actually works BEFORE pruning old files or committing manifest
echo "Verifying installed package..."
INSTALLED_OUT="$(env -u PYTHONPATH "$GTM_LINK" --version)"
if [[ "$INSTALLED_OUT" != "$APP_NAME $NEW_VERSION" ]]; then
  echo "Error: Post-install verification failed (got: '$INSTALLED_OUT', expected: '$APP_NAME $NEW_VERSION')." >&2
  exit 1
fi
echo "  Verified: $INSTALLED_OUT"

# 8. Clean up legacy pre-2026.0 desktop/icon files and stale entries from previous manifest
rm -f "$APP_DIR/gnome-theme-manager.desktop" "$SCALABLE_APP_DIR/gnome-theme-manager.svg"

if [[ -f "$OLD_MANIFEST_COPY" ]]; then
  while IFS= read -r old_file; do
    [[ -n "$old_file" ]] || continue
    if ! grep -Fxq "$old_file" "$NEW_MANIFEST"; then
      if [[ -f "$old_file" || -L "$old_file" ]]; then
        rm -f "$old_file"
      fi
    fi
  done < "$OLD_MANIFEST_COPY"
fi

# 9. Commit new version and manifest
echo "$NEW_VERSION" > "$VERSION_FILE"
cp "$NEW_MANIFEST" "$MANIFEST_FILE"

# 10. Refresh desktop database and icon cache when tools and index exist (no silent failures)
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$APP_DIR"
else
  echo "Note: 'update-desktop-database' not found; skipped desktop cache refresh." >&2
fi

if [[ -f "$HICOLOR_DIR/index.theme" ]] && command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -f -t "$HICOLOR_DIR"
elif ! command -v gtk-update-icon-cache >/dev/null 2>&1; then
  echo "Note: 'gtk-update-icon-cache' not found; skipped icon cache refresh." >&2
else
  echo "Note: '$HICOLOR_DIR/index.theme' missing; skipped icon cache refresh." >&2
fi

# 11. Auto-capture User Default only when running against real home with an active gsettings session
if [[ "$PREFIX" == "$HOME/.local" && -z "$CUSTOM_DATA_DIR" ]]; then
  if [[ -n "${DBUS_SESSION_BUS_ADDRESS:-}" ]] && command -v gsettings >/dev/null 2>&1; then
    "$GTM_LINK" reset-user --init
  else
    echo "Note: Skipping initial 'User Default' capture (no active D-Bus/gsettings session); it will auto-capture on first launch."
  fi
fi

echo ""
if [[ -n "$OLD_VERSION" ]]; then
  echo "Done! Upgraded $APP_NAME from $OLD_VERSION to $NEW_VERSION."
else
  echo "Done! Installed $APP_NAME $NEW_VERSION."
fi
echo "You can now safely move or delete $SCRIPT_DIR."
echo ""
echo "Launch from your Ubuntu App Grid ('$APP_NAME') or run:"
echo "  $LAUNCHER_DST   (opens GUI)"
echo "  $GTM_LINK --help   (one-command CLI)"
echo ""
echo "To uninstall later:"
echo "  $UNINSTALL_DST"

if [[ ":$PATH:" != *":$BIN_DIR:"* ]]; then
  echo ""
  echo "Note: Add $BIN_DIR to your PATH if 'gtm' is not found in a new terminal:"
  echo "  export PATH=\"$BIN_DIR:\$PATH\""
fi
