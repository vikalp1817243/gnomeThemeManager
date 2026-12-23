"""Cached preview extractors for themes, icons, cursors, and font metadata."""

from __future__ import annotations

import os
import re
import shutil
import struct
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .scanner import InstalledTheme, find_icon_preview

# ---------------------------------------------------------------------------
# Theme Color Palette Extraction
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ThemePalette:
    bg: str
    header: str
    accent: str
    fg: str
    dots: tuple[str, str, str]
    is_light: bool = False


_THEME_CACHE: dict[tuple[str, float], ThemePalette] = {}
_HEX_COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
_DEFINE_COLOR_RE = re.compile(r"@define-color\s+([A-Za-z0-9_-]+)\s+([^;]+);")
_RESOURCE_IMPORT_RE = re.compile(r'@import\s+url\("resource://([^"]+)"\)')


def _normalize_hex(val: str) -> Optional[str]:
    v = val.strip()
    if not _HEX_COLOR_RE.match(v):
        return None
    h = v[1:]
    if len(h) == 3:
        return f"#{h[0]*2}{h[1]*2}{h[2]*2}".lower()
    if len(h) == 8:
        return f"#{h[:6]}".lower()
    return f"#{h}".lower()


def _parse_rgb_func(val: str) -> Optional[str]:
    m = re.match(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)", val.strip())
    if not m:
        return None
    r, g, b = (max(0, min(255, int(m.group(i)))) for i in (1, 2, 3))
    return f"#{r:02x}{g:02x}{b:02x}"


def _luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return 0.2
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255.0


def _resolve_color_map(text: str) -> dict[str, str]:
    raw: dict[str, str] = {}
    for m in _DEFINE_COLOR_RE.finditer(text):
        raw[m.group(1)] = m.group(2).strip()

    resolved: dict[str, str] = {}

    def _resolve(name: str, depth: int = 0) -> Optional[str]:
        if depth > 6 or name not in raw:
            return None
        if name in resolved:
            return resolved[name]
        val = raw[name]
        hx = _normalize_hex(val) or _parse_rgb_func(val)
        if hx:
            resolved[name] = hx
            return hx
        if val.startswith("@"):
            ref = val[1:].strip()
            target = _resolve(ref, depth + 1)
            if target:
                resolved[name] = target
                return target
        return None

    for k in raw:
        _resolve(k)
    return resolved


def _read_gresource_css(theme_dir: Path, gtk_subdir: str, res_path: str) -> str:
    gres_file = theme_dir / gtk_subdir / "gtk.gresource"
    if not gres_file.is_file():
        return ""
    # Fast in-process Gio.Resource path first
    try:
        import gi

        gi.require_version("Gio", "2.0")
        from gi.repository import Gio

        resource = Gio.Resource.load(str(gres_file))
        for candidate in (res_path, res_path.replace("gtk.css", "gtk-dark.css")):
            try:
                data = resource.lookup_data(candidate, Gio.ResourceLookupFlags.NONE)
                if data is not None:
                    raw = data.get_data()
                    if raw:
                        return raw.decode("utf-8", errors="replace")
            except Exception:
                continue
    except Exception:
        pass
    # Fallback to gresource CLI if present
    if shutil.which("gresource"):
        try:
            out = subprocess.run(
                ["gresource", "extract", str(gres_file), res_path],
                capture_output=True,
                text=True,
                timeout=2,
            )
            if out.returncode == 0 and out.stdout:
                return out.stdout
        except Exception:
            pass
    return ""


def _read_theme_css(theme_dir: Path, prefer_shell: bool = False) -> str:
    candidates = []
    if prefer_shell:
        candidates.extend([
            ("gnome-shell", "gnome-shell.css"),
            ("gtk-3.0", "gtk-dark.css"),
            ("gtk-3.0", "gtk.css"),
        ])
    else:
        candidates.extend([
            ("gtk-3.0", "gtk-dark.css" if "dark" in theme_dir.name.lower() else "gtk.css"),
            ("gtk-3.0", "gtk.css"),
            ("gtk-4.0", "gtk.css"),
            ("gnome-shell", "gnome-shell.css"),
        ])

    for subdir, filename in candidates:
        css_file = theme_dir / subdir / filename
        if not css_file.is_file():
            continue
        try:
            text = css_file.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        if "@define-color" in text:
            return text
        m = _RESOURCE_IMPORT_RE.search(text)
        if m and subdir in ("gtk-3.0", "gtk-4.0"):
            extracted = _read_gresource_css(theme_dir, subdir, m.group(1))
            if extracted:
                return extracted
        if text.strip():
            return text
    return ""


def _sample_thumbnail_palette(theme_dir: Path) -> Optional[ThemePalette]:
    for rel in ("gtk-3.0/thumbnail.png", "gtk-4.0/thumbnail.png", "gnome-shell/thumbnail.png"):
        thumb = theme_dir / rel
        if not thumb.is_file():
            continue
        try:
            from PIL import Image

            with Image.open(thumb) as img:
                rgb = img.convert("RGB").resize((48, 32))
                pixels = list(rgb.getdata())
            if not pixels:
                continue
            top_px = pixels[: 48 * 8]
            body_px = pixels[48 * 10 :]

            def _avg(px_list: list[tuple[int, int, int]]) -> str:
                n = max(1, len(px_list))
                return "#{:02x}{:02x}{:02x}".format(
                    sum(p[0] for p in px_list) // n,
                    sum(p[1] for p in px_list) // n,
                    sum(p[2] for p in px_list) // n,
                )

            header = _avg(top_px)
            bg = _avg(body_px)
            # Pick most saturated pixel as accent
            best_acc = max(pixels, key=lambda p: max(p) - min(p))
            accent = f"#{best_acc[0]:02x}{best_acc[1]:02x}{best_acc[2]:02x}"
            is_light = _luminance(bg) > 0.55
            fg = "#242424" if is_light else "#e4e4e7"
            return ThemePalette(
                bg=bg,
                header=header,
                accent=accent,
                fg=fg,
                dots=(fg if is_light else "#e5e5e5", accent, "#6b7280"),
                is_light=is_light,
            )
        except Exception:
            continue
    return None


def _pick_shell_colors(text: str) -> tuple[Optional[str], Optional[str]]:
    bgs = [_parse_rgb_func(m.group(1)) or _normalize_hex(m.group(1)) for m in re.finditer(r"background-color\s*:\s*([^;]+);", text)]
    bgs = [c for c in bgs if c]
    accent = None
    bg = None
    for c in bgs[:40]:
        r, g, b = int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)
        sat = max(r, g, b) - min(r, g, b)
        if sat > 45 and accent is None:
            accent = c
        elif bg is None and c not in ("#ffffff", "#000000"):
            bg = c
    return bg, accent


def extract_theme_palette(theme_or_path: InstalledTheme | Path, is_shell: bool = False) -> ThemePalette:
    """Extract a crisp preview palette for a GTK or Shell theme (cached by path + mtime)."""
    theme_dir = theme_or_path.path if isinstance(theme_or_path, InstalledTheme) else theme_or_path
    try:
        mtime = theme_dir.stat().st_mtime
    except OSError:
        mtime = 0.0
    key = (f"{theme_dir.resolve()}::{'shell' if is_shell else 'gtk'}", mtime)
    if key in _THEME_CACHE:
        return _THEME_CACHE[key]

    name_lower = theme_dir.name.lower()
    is_default_light = "light" in name_lower and "dark" not in name_lower

    css = _read_theme_css(theme_dir, prefer_shell=is_shell)
    cmap = _resolve_color_map(css) if css else {}

    def _first(*names: str) -> Optional[str]:
        for n in names:
            if n in cmap:
                return cmap[n]
        return None

    bg = _first("theme_bg_color", "window_bg_color", "bg_color", "card_bg_color")
    header = _first("headerbar_bg_color", "titlebar_bg_color", "insensitive_bg_color", "theme_base_color")
    accent = _first("theme_selected_bg_color", "accent_bg_color", "accent_color", "selected_bg_color", "purple", "blue")
    fg = _first("theme_fg_color", "window_fg_color", "fg_color")

    if is_shell and css:
        s_bg, s_acc = _pick_shell_colors(css)
        bg = bg or s_bg
        accent = accent or s_acc

    if not bg or not accent:
        sampled = _sample_thumbnail_palette(theme_dir)
        if sampled is not None:
            _THEME_CACHE[key] = sampled
            return sampled

    if not bg:
        bg = "#e8e8ec" if is_default_light else "#26262b"
    if not header:
        header = "#d8d8de" if _luminance(bg) > 0.55 else "#32303c"
    if not accent:
        if "dracula" in name_lower or "purple" in name_lower:
            accent = "#bd93f9"
        elif "lavanda" in name_lower:
            accent = "#8b5cf6" if "dark" in name_lower else "#60a5fa"
        elif "sea" in name_lower or "teal" in name_lower:
            accent = "#2dd4bf"
        elif "yaru" in name_lower:
            accent = "#e95420"
        else:
            accent = "#8b5cf6"
    if not fg:
        fg = "#1f2937" if _luminance(bg) > 0.55 else "#e4e4e7"

    is_light = _luminance(bg) > 0.55
    dot3 = "#34d399" if is_shell or "sea" in name_lower else ("#9ca3af" if not is_light else "#6b7280")
    if "dracula" in name_lower:
        dots = ("#f8f8f2", "#bd93f9", "#50fa7a") if is_shell else ("#f8f8f2", "#9ca3af", "#6272a4")
    elif "lavanda" in name_lower and "sea" in name_lower:
        header = "#8b5cf6" if "dark" not in name_lower else "#2a9d8f"
        dots = ("#c084fc", "#60a5fa", "#5eead4")
    else:
        dots = (fg, accent, dot3)

    palette = ThemePalette(
        bg=bg,
        header=header,
        accent=accent,
        fg=fg,
        dots=dots,
        is_light=is_light,
    )
    _THEME_CACHE[key] = palette
    return palette


# ---------------------------------------------------------------------------
# Icon Multi-Preview Lookup (up to 4 icons)
# ---------------------------------------------------------------------------

_ICON_PREVIEW_CACHE: dict[tuple[str, float, int], list[Path]] = {}

_PREVIEW_SLOTS: tuple[tuple[str, ...], ...] = (
    ("folder", "inode-directory"),
    ("firefox", "org.mozilla.firefox", "web-browser", "google-chrome", "chromium"),
    ("utilities-terminal", "org.gnome.Terminal", "terminal", "gnome-terminal"),
    ("preferences-system", "org.gnome.Settings", "gnome-settings-theme", "systemsettings"),
)

_ICON_SUBDIRS: tuple[str, ...] = (
    "places/scalable",
    "places/64",
    "places/48",
    "scalable/places",
    "64x64/places",
    "48x48/places",
    "256x256/places",
    "apps/scalable",
    "apps/64",
    "apps/48",
    "scalable/apps",
    "64x64/apps",
    "48x48/apps",
    "256x256/apps",
    "categories/scalable",
    "categories/48",
    "48x48/categories",
    "preferences/scalable",
    "preferences/48",
    "48x48/preferences",
)


def find_icon_previews(icon_dir: Path, limit: int = 4) -> list[Path]:
    """Return up to `limit` representative icon files inside `icon_dir` (cached)."""
    try:
        mtime = icon_dir.stat().st_mtime
    except OSError:
        mtime = 0.0
    key = (str(icon_dir), mtime, limit)
    if key in _ICON_PREVIEW_CACHE:
        return _ICON_PREVIEW_CACHE[key]

    found: list[Path] = []
    seen_real: set[str] = set()

    for names in _PREVIEW_SLOTS:
        if len(found) >= limit:
            break
        hit: Optional[Path] = None
        for name in names:
            for sub in _ICON_SUBDIRS:
                for ext in (".svg", ".png"):
                    cand = icon_dir / sub / f"{name}{ext}"
                    if cand.is_file():
                        hit = cand
                        break
                if hit:
                    break
            if hit:
                break
        if hit:
            rp = str(hit.resolve())
            if rp not in seen_real:
                seen_real.add(rp)
                found.append(hit)

    # Always try existing fallback for folder icon if slot 0 missed
    if not found:
        single = find_icon_preview(icon_dir)
        if single is not None:
            found.append(single)

    _ICON_PREVIEW_CACHE[key] = found
    return found


# ---------------------------------------------------------------------------
# Pure-Python Xcursor Preview Decoder (No extra dependencies)
# ---------------------------------------------------------------------------

_CURSOR_CACHE: dict[tuple[str, float, int], Optional[object]] = {}
_XCUR_IMAGE_TYPE = 0xFFFD0002


def _parse_xcursor_bytes(data: bytes, target_size: int = 32) -> Optional[tuple[int, int, bytes]]:
    """Parse an Xcursor binary file and return (width, height, bgra_premul_bytes)."""
    if len(data) < 16 or data[:4] != b"Xcur":
        return None
    header_size, _version, ntoc = struct.unpack_from("<III", data, 4)
    if ntoc == 0 or header_size < 16 or 16 + ntoc * 12 > len(data):
        return None

    toc_entries: list[tuple[int, int]] = []
    off = header_size
    for _ in range(ntoc):
        if off + 12 > len(data):
            break
        ctype, subtype, pos = struct.unpack_from("<III", data, off)
        off += 12
        if ctype == _XCUR_IMAGE_TYPE:
            toc_entries.append((subtype, pos))

    if not toc_entries:
        return None

    # Pick nominal size closest to target_size (prefer >= target_size on ties)
    toc_entries.sort(key=lambda item: (abs(item[0] - target_size), -item[0]))
    _nominal, pos = toc_entries[0]

    if pos + 36 > len(data):
        return None
    chunk_hdr, chunk_type, _sub, _ver, width, height, _xhot, _yhot, _delay = struct.unpack_from(
        "<IIIIIIIII", data, pos
    )
    if chunk_type != _XCUR_IMAGE_TYPE or width == 0 or height == 0 or width > 512 or height > 512:
        return None
    pix_start = pos + chunk_hdr
    pix_len = width * height * 4
    if pix_start + pix_len > len(data):
        return None
    return width, height, data[pix_start : pix_start + pix_len]


def find_cursor_file(cursor_dir: Path) -> Optional[Path]:
    cursors_sub = cursor_dir / "cursors"
    if not cursors_sub.is_dir():
        return None
    for name in ("left_ptr", "default", "arrow", "pointer", "top_left_arrow"):
        cand = cursors_sub / name
        if cand.exists():
            try:
                resolved = cand.resolve()
                if resolved.is_file():
                    return resolved
            except OSError:
                continue
    # Fallback: first regular file in cursors/
    try:
        for entry in sorted(cursors_sub.iterdir()):
            if entry.is_file():
                return entry.resolve()
    except OSError:
        pass
    return None


def load_cursor_texture(cursor_dir: Path, target_size: int = 32):
    """Return a Gdk.MemoryTexture preview for the cursor theme, or None."""
    cur_file = find_cursor_file(cursor_dir)
    if cur_file is None:
        return None
    try:
        mtime = cur_file.stat().st_mtime
    except OSError:
        return None
    key = (str(cur_file), mtime, target_size)
    if key in _CURSOR_CACHE:
        return _CURSOR_CACHE[key]

    try:
        parsed = _parse_xcursor_bytes(cur_file.read_bytes(), target_size=target_size)
        if parsed is None:
            _CURSOR_CACHE[key] = None
            return None
        width, height, pixels = parsed

        import gi

        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk, GLib

        tex = Gdk.MemoryTexture.new(
            width,
            height,
            Gdk.MemoryFormat.B8G8R8A8_PREMULTIPLIED,
            GLib.Bytes.new(pixels),
            width * 4,
        )
        _CURSOR_CACHE[key] = tex
        return tex
    except Exception:
        _CURSOR_CACHE[key] = None
        return None


# ---------------------------------------------------------------------------
# Font Metadata via fontconfig (fc-query / fc-list)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class FontMeta:
    name: str
    family: str
    style: str
    is_variable: bool
    is_monospace: bool
    file_count: int
    path: Optional[Path] = None


_FONT_EXTS = {".ttf", ".otf", ".ttc"}
_SYS_FONTS_CACHE: Optional[list[FontMeta]] = None


def _is_mono_entry(family: str, spacing: str) -> bool:
    sp = spacing.strip()
    if sp in ("90", "100", "110"):
        return True
    low = family.lower()
    return any(tok in low for tok in ("mono", "code", "console", "courier", "hack", "iosevka", "terminus"))


def _query_font_files(files: list[Path]) -> dict[str, tuple[str, str, bool, bool]]:
    """Return mapping file_path -> (family, style, is_variable, is_mono) via fc-query."""
    out: dict[str, tuple[str, str, bool, bool]] = {}
    if not files or not shutil.which("fc-query"):
        return out
    try:
        res = subprocess.run(
            ["fc-query", "--format=%{file}\t%{family[0]}\t%{style[0]}\t%{variable}\t%{spacing}\n"]
            + [str(f) for f in files[:200]],
            capture_output=True,
            text=True,
            timeout=6,
        )
        if res.returncode != 0:
            return out
        for line in res.stdout.splitlines():
            parts = line.split("\t")
            if len(parts) < 5:
                continue
            fpath, fam, style, var_str, spacing = (p.strip() for p in parts[:5])
            if not fpath:
                continue
            is_var = var_str.lower() == "true"
            is_mono = _is_mono_entry(fam, spacing)
            # Keep first occurrence per file (variable fonts emit multiple instances)
            if fpath not in out or (is_var and not out[fpath][2]):
                out[fpath] = (fam or Path(fpath).stem, style or ("Variable" if is_var else "Regular"), is_var, is_mono)
    except Exception:
        pass
    return out


def inspect_user_font_packs(items: list[Path]) -> list[FontMeta]:
    """Inspect user-installed font files/folders in ~/.local/share/fonts."""
    all_files: list[Path] = []
    pack_files: dict[Path, list[Path]] = {}
    for item in items:
        if item.is_file() and item.suffix.lower() in _FONT_EXTS:
            pack_files[item] = [item]
            all_files.append(item)
        elif item.is_dir():
            sub = sorted(p for p in item.rglob("*") if p.is_file() and p.suffix.lower() in _FONT_EXTS)
            pack_files[item] = sub
            all_files.extend(sub[:5])

    queried = _query_font_files(all_files)
    results: list[FontMeta] = []
    for item in items:
        files = pack_files.get(item, [])
        if not files:
            results.append(
                FontMeta(
                    name=item.stem if item.is_file() else item.name,
                    family=item.stem if item.is_file() else item.name,
                    style="Font Pack",
                    is_variable=False,
                    is_monospace=_is_mono_entry(item.name, ""),
                    file_count=0,
                    path=item,
                )
            )
            continue
        meta_hits = [queried[str(f)] for f in files if str(f) in queried]
        if meta_hits:
            fam, style, is_var, is_mono = meta_hits[0]
            any_var = any(m[2] for m in meta_hits) or "variable" in item.name.lower()
            any_mono = any(m[3] for m in meta_hits)
            display = fam
            if any_var and "variable" not in display.lower():
                display = f"{fam} Variable" if item.is_file() and "variable" in item.name.lower() else fam
            style_label = "Variable weight" if any_var else style
        else:
            display = item.stem if item.is_file() else item.name
            fam = display.split("-")[0]
            any_var = "variable" in item.name.lower()
            any_mono = _is_mono_entry(display, "")
            style_label = "Variable weight" if any_var else "Regular"
        results.append(
            FontMeta(
                name=display,
                family=fam,
                style=style_label,
                is_variable=any_var,
                is_monospace=any_mono,
                file_count=len(files),
                path=item,
            )
        )
    return results


def scan_system_fonts_meta(force: bool = False) -> list[FontMeta]:
    """Return deduplicated system font families with monospace & variable flags (cached)."""
    global _SYS_FONTS_CACHE
    if _SYS_FONTS_CACHE is not None and not force:
        return _SYS_FONTS_CACHE

    if not shutil.which("fc-list"):
        _SYS_FONTS_CACHE = []
        return _SYS_FONTS_CACHE

    try:
        res = subprocess.run(
            ["fc-list", "--format=%{family[0]}\t%{style[0]}\t%{variable}\t%{spacing}\n"],
            capture_output=True,
            text=True,
            timeout=6,
        )
        if res.returncode != 0:
            _SYS_FONTS_CACHE = []
            return _SYS_FONTS_CACHE
    except Exception:
        _SYS_FONTS_CACHE = []
        return _SYS_FONTS_CACHE

    by_family: dict[str, list[tuple[str, bool, bool]]] = {}
    for line in res.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) < 4:
            continue
        fam, style, var_str, spacing = (p.strip() for p in parts[:4])
        if not fam:
            continue
        by_family.setdefault(fam, []).append((style or "Regular", var_str.lower() == "true", _is_mono_entry(fam, spacing)))

    entries: list[FontMeta] = []
    for fam in sorted(by_family.keys(), key=str.lower):
        rows = by_family[fam]
        is_var = any(r[1] for r in rows)
        is_mono = any(r[2] for r in rows)
        styles = sorted({r[0] for r in rows if r[0]})
        style_txt = "Variable weight" if is_var else (styles[0] if len(styles) == 1 else f"{len(styles)} styles")
        entries.append(
            FontMeta(
                name=fam,
                family=fam,
                style=style_txt,
                is_variable=is_var,
                is_monospace=is_mono,
                file_count=len(rows),
                path=None,
            )
        )

    _SYS_FONTS_CACHE = entries
    return entries


def split_pango_font(font_str: str) -> tuple[str, str]:
    """Split a Pango font string like 'Liberation Mono Bold 12' -> ('Liberation Mono', 'Bold • 12pt')."""
    s = (font_str or "").strip()
    if not s:
        return "Default", "System default"
    parts = s.split()
    size = ""
    if parts and re.match(r"^\d+(?:\.\d+)?$", parts[-1]):
        size = parts.pop()
    known_styles = {
        "thin", "extralight", "ultralight", "light", "semilight", "book",
        "regular", "medium", "semibold", "demibold", "bold", "extrabold",
        "ultrabold", "black", "heavy", "italic", "oblique", "condensed",
    }
    style_parts: list[str] = []
    while parts and parts[-1].lower() in known_styles:
        style_parts.insert(0, parts.pop())
    family = " ".join(parts) or s
    style = " ".join(style_parts) or "Regular"
    meta = f"{style} • {size}pt" if size else style
    return family, meta


def clear_preview_caches() -> None:
    """Clear in-memory preview caches after installs/deletes."""
    _THEME_CACHE.clear()
    _ICON_PREVIEW_CACHE.clear()
    _CURSOR_CACHE.clear()
    global _SYS_FONTS_CACHE
    _SYS_FONTS_CACHE = None
