"""Shared UI utility helpers."""

from __future__ import annotations

import gi

gi.require_version("GLib", "2.0")
from gi.repository import GLib


def esc(text: str) -> str:
    """Escape text for GTK/Adwaita labels and ActionRow titles/subtitles (Pango markup)."""
    return GLib.markup_escape_text(text or "", -1)
