"""Application-wide CSS theme engine: Obsidian (default), Dark, Light, and System."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gtk

from ..core import app_config

_ACTIVE_PROVIDER: Gtk.CssProvider | None = None

_SHARED_STRUCTURAL_CSS = """
.gtm-sidebar {
  min-width: 222px;
  transition: min-width 180ms ease-out;
}
.gtm-sidebar.collapsed {
  min-width: 64px;
}

.gtm-brand-title {
  font-size: 14.5px;
  font-weight: 700;
  letter-spacing: -0.01em;
}

.gtm-plus-btn {
  min-width: 28px;
  min-height: 28px;
  padding: 0;
  border-radius: 8px;
}

.gtm-nav-btn {
  min-height: 38px;
  padding: 4px 10px 4px 6px;
  border-radius: 10px;
  border: 1px solid transparent;
  background: transparent;
  box-shadow: none;
  font-weight: 500;
  font-size: 13.5px;
  transition: background-color 140ms ease, border-color 140ms ease;
}
.gtm-sidebar.collapsed .gtm-nav-btn {
  padding: 4px;
  min-width: 44px;
  min-height: 40px;
}

.gtm-nav-indicator {
  min-width: 3px;
  min-height: 20px;
  border-radius: 2px;
  background-color: transparent;
  transition: background-color 140ms ease;
}

.gtm-footer-label {
  font-size: 11.5px;
}

.gtm-page-title {
  font-size: 26px;
  font-weight: 700;
  letter-spacing: -0.02em;
}
.gtm-page-subtitle {
  font-size: 13.5px;
}
.gtm-section-title {
  font-size: 16px;
  font-weight: 600;
}
.gtm-section-meta {
  font-size: 12.5px;
}
.gtm-card-title {
  font-size: 14px;
  font-weight: 600;
}
.gtm-card-sub {
  font-size: 12px;
}
.gtm-metric-label {
  font-size: 12px;
}
.gtm-metric-value {
  font-size: 14.5px;
  font-weight: 600;
}

.gtm-card {
  border-radius: 12px;
  padding: 14px 16px;
}
.gtm-card-compact {
  border-radius: 11px;
  padding: 12px 14px;
}
.gtm-panel-group {
  border-radius: 13px;
}
.gtm-panel-row {
  padding: 13px 16px;
}

.gtm-dropzone {
  border-radius: 12px;
  border-style: dashed;
  border-width: 1.5px;
  padding: 28px 24px;
  transition: border-color 150ms ease, background-color 150ms ease;
}
.gtm-dropzone-footer {
  padding: 12px 16px;
  border-bottom-left-radius: 12px;
  border-bottom-right-radius: 12px;
}

.gtm-pill {
  min-height: 28px;
  padding: 4px 14px;
  border-radius: 999px;
  font-size: 12.5px;
  font-weight: 500;
  box-shadow: none;
  transition: background-color 140ms ease, border-color 140ms ease;
}

.gtm-badge-active {
  padding: 2px 9px;
  border-radius: 999px;
  font-size: 11.5px;
  font-weight: 600;
}
.gtm-badge-tag {
  padding: 2px 9px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 500;
}

.gtm-btn-primary {
  border-radius: 8px;
  padding: 6px 16px;
  font-weight: 600;
  font-size: 13px;
  border: none;
}
.gtm-btn-secondary {
  border-radius: 8px;
  padding: 6px 14px;
  font-weight: 500;
  font-size: 13px;
}
.gtm-btn-icon {
  min-width: 32px;
  min-height: 32px;
  padding: 0;
  border-radius: 8px;
}

.gtm-search {
  border-radius: 9px;
  min-height: 34px;
  min-width: 170px;
}

.gtm-font-glyph {
  font-size: 17px;
  font-weight: 600;
  min-width: 34px;
}
.gtm-font-glyph-box {
  min-width: 30px;
  min-height: 26px;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 700;
}

.gtm-swatch-frame {
  border-radius: 8px;
}
.gtm-wall-thumb {
  border-radius: 9px;
}
.gtm-wall-thumb-bg {
  border-radius: 9px;
  background-color: rgba(12, 10, 16, 0.72);
}
.gtm-brand-btn {
  padding: 2px;
  border-radius: 9px;
  background: transparent;
  border: 1px solid transparent;
  box-shadow: none;
}
.gtm-brand-btn:hover {
  background-color: rgba(139, 92, 246, 0.22);
  border-color: rgba(167, 139, 250, 0.35);
}
.gtm-accent-dot {
  min-width: 11px;
  min-height: 11px;
  border-radius: 999px;
}

.gtm-flowbox > flowboxchild {
  padding: 0;
  margin: 0;
  background: transparent;
  border: none;
  outline: none;
}
.gtm-flowbox > flowboxchild:focus {
  outline: none;
}

.gtm-segmented {
  border-radius: 10px;
  padding: 3px;
}
.gtm-seg-btn {
  border-radius: 8px;
  padding: 6px 14px;
  font-size: 13px;
  font-weight: 500;
  border: none;
  background: transparent;
  box-shadow: none;
}

.gtm-theme-card {
  border-radius: 12px;
  padding: 12px 14px;
  transition: border-color 150ms ease, box-shadow 150ms ease, background-color 150ms ease;
}

.gtm-wall-card {
  border-radius: 12px;
  padding: 10px;
  transition: border-color 150ms ease, box-shadow 150ms ease;
}
.gtm-wall-card-active {
  border-radius: 12px;
  padding: 10px;
}
.gtm-wall-tile {
  border-radius: 10px;
  padding: 0;
  border: 2px solid transparent;
  background-color: rgba(24, 21, 30, 0.85);
  transition: border-color 140ms ease, box-shadow 140ms ease;
}
.gtm-wall-tile:hover {
  border-color: rgba(255, 255, 255, 0.25);
}
.gtm-wall-tile.active {
  border-color: #8b5cf6;
  box-shadow: 0 0 0 1px rgba(139, 92, 246, 0.35), 0 0 16px rgba(139, 92, 246, 0.22);
}
.gtm-wall-tile-btn {
  padding: 0;
  border: none;
  background: transparent;
  box-shadow: none;
  border-radius: 8px;
}
.gtm-wall-close {
  min-width: 26px;
  min-height: 26px;
  padding: 0;
  border-radius: 999px;
  background-color: rgba(20, 18, 24, 0.78);
  color: #ffffff;
  border: 1px solid rgba(255, 255, 255, 0.16);
}
.gtm-wall-close:hover {
  background-color: rgba(220, 38, 38, 0.90);
  border-color: rgba(255, 255, 255, 0.30);
}
.gtm-wall-check {
  min-width: 26px;
  min-height: 26px;
  border-radius: 999px;
  background-color: #8b5cf6;
  color: #ffffff;
  font-weight: 700;
  font-size: 13px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.45);
}
"""

_OBSIDIAN_CSS = """
window.gtm-window,
.gtm-window {
  background-color: #131018;
  background-image: radial-gradient(ellipse at 50% -8%, rgba(139, 92, 246, 0.16) 0%, rgba(19, 16, 24, 0.0) 48%);
  color: #f3f1f7;
}

.gtm-headerbar {
  background-color: rgba(25, 21, 31, 0.94);
  border-bottom: 1px solid rgba(255, 255, 255, 0.07);
  box-shadow: none;
  min-height: 46px;
}
.gtm-headerbar .gtm-window-title {
  color: #f3f1f7;
  font-weight: 600;
  font-size: 13.5px;
}
.gtm-headerbar button {
  color: #cfcad9;
  border-radius: 8px;
}
.gtm-headerbar button:hover {
  background-color: rgba(255, 255, 255, 0.08);
  color: #ffffff;
}

.gtm-sidebar {
  background-color: #17141d;
  border-right: 1px solid rgba(255, 255, 255, 0.07);
}
.gtm-sidebar-footer {
  border-top: 1px solid rgba(255, 255, 255, 0.07);
}
.gtm-brand-title {
  color: #f6f4fa;
}
.gtm-plus-btn {
  background-color: rgba(255, 255, 255, 0.07);
  border: 1px solid rgba(255, 255, 255, 0.09);
  color: #ebe8f2;
}
.gtm-plus-btn:hover {
  background-color: rgba(139, 92, 246, 0.25);
  border-color: rgba(139, 92, 246, 0.5);
  color: #ffffff;
}

.gtm-nav-btn {
  color: #cac4d6;
}
.gtm-nav-btn:hover {
  background-color: rgba(255, 255, 255, 0.05);
  color: #f5f3fa;
}
.gtm-nav-btn.active {
  background-image: linear-gradient(90deg, rgba(139, 92, 246, 0.30) 0%, rgba(139, 92, 246, 0.11) 100%);
  border-color: rgba(167, 139, 250, 0.20);
  color: #ffffff;
  font-weight: 600;
}
.gtm-nav-btn.active .gtm-nav-indicator {
  background-color: #a78bfa;
}
.gtm-sidebar.collapsed .gtm-nav-btn.active {
  border-left: 3px solid #a78bfa;
}

.gtm-footer-label {
  color: #8f889e;
}
.gtm-page-title {
  color: #f6f4fa;
}
.gtm-page-subtitle,
.gtm-section-meta,
.gtm-metric-label,
.gtm-card-sub {
  color: #9f98ae;
}
.gtm-section-title,
.gtm-card-title,
.gtm-metric-value {
  color: #f3f1f7;
}

.gtm-card,
.gtm-card-compact,
.gtm-panel-group,
.gtm-theme-card,
.gtm-wall-card {
  background-color: rgba(31, 27, 38, 0.94);
  border: 1px solid rgba(255, 255, 255, 0.08);
  box-shadow: 0 2px 10px rgba(0, 0, 0, 0.18);
}
.gtm-theme-card:hover,
.gtm-wall-card:hover {
  border-color: rgba(255, 255, 255, 0.16);
  background-color: rgba(37, 32, 45, 0.96);
}
.gtm-card-active,
.gtm-theme-card.active,
.gtm-wall-card.active {
  background-color: rgba(36, 30, 48, 0.96);
  border: 1px solid #8b5cf6;
  box-shadow: 0 0 0 1px rgba(139, 92, 246, 0.28), 0 0 20px rgba(139, 92, 246, 0.18);
}

.gtm-inner-card {
  background-color: rgba(22, 19, 28, 0.65);
  border: 1px solid rgba(255, 255, 255, 0.07);
  border-radius: 10px;
  padding: 12px 14px;
}

.gtm-row-sep {
  border-top: 1px solid rgba(255, 255, 255, 0.065);
}
.gtm-col-sep {
  border-left: 1px solid rgba(255, 255, 255, 0.08);
}

.gtm-dropzone-outer {
  background-color: rgba(28, 24, 35, 0.92);
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 14px;
  padding: 12px 12px 0 12px;
}
.gtm-dropzone {
  background-color: rgba(42, 37, 49, 0.58);
  border-color: rgba(255, 255, 255, 0.18);
}
.gtm-dropzone:hover,
.gtm-dropzone.drag-over {
  border-color: #a78bfa;
  background-color: rgba(139, 92, 246, 0.10);
}
.gtm-dropzone-icon {
  color: #a78bfa;
}
.gtm-dropzone-footer {
  border-top: 1px solid rgba(255, 255, 255, 0.06);
}

.gtm-pill {
  background-color: rgba(255, 255, 255, 0.03);
  border: 1px solid rgba(255, 255, 255, 0.11);
  color: #c8c2d4;
}
.gtm-pill:hover {
  background-color: rgba(255, 255, 255, 0.08);
  color: #f3f1f7;
}
.gtm-pill.active {
  background-color: rgba(139, 92, 246, 0.24);
  border-color: rgba(167, 139, 250, 0.42);
  color: #f5f3ff;
  font-weight: 600;
}

.gtm-badge-active {
  background-color: rgba(139, 92, 246, 0.22);
  color: #c4b5fd;
  border: 1px solid rgba(167, 139, 250, 0.28);
}
.gtm-badge-tag {
  background-color: rgba(255, 255, 255, 0.08);
  color: #cbc6d6;
  border: 1px solid rgba(255, 255, 255, 0.06);
}

.gtm-btn-primary {
  background-image: linear-gradient(135deg, #8b5cf6 0%, #7c3aed 100%);
  color: #ffffff;
  box-shadow: 0 2px 10px rgba(124, 58, 237, 0.32);
}
.gtm-btn-primary:hover {
  background-image: linear-gradient(135deg, #9d74f8 0%, #8b5cf6 100%);
}
.gtm-btn-primary:disabled {
  opacity: 0.55;
}

.gtm-btn-secondary {
  background-color: rgba(255, 255, 255, 0.07);
  border: 1px solid rgba(255, 255, 255, 0.11);
  color: #efecf6;
}
.gtm-btn-secondary:hover {
  background-color: rgba(255, 255, 255, 0.13);
}
.gtm-btn-danger-hover:hover {
  background-color: rgba(239, 68, 68, 0.20);
  border-color: rgba(248, 113, 113, 0.45);
  color: #fecaca;
}

.gtm-btn-icon {
  background-color: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(255, 255, 255, 0.09);
  color: #d6d1e0;
}
.gtm-btn-icon:hover {
  background-color: rgba(255, 255, 255, 0.11);
  color: #ffffff;
}
.gtm-btn-trash:hover {
  background-color: rgba(239, 68, 68, 0.20);
  border-color: rgba(248, 113, 113, 0.40);
  color: #fca5a5;
}

.gtm-search {
  background-color: rgba(34, 30, 41, 0.96);
  border: 1px solid rgba(255, 255, 255, 0.10);
  color: #f3f1f7;
}
.gtm-search:focus-within {
  border-color: #8b5cf6;
}

.gtm-dropdown > button {
  background-color: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(255, 255, 255, 0.10);
  border-radius: 8px;
  color: #f0edf6;
  min-height: 32px;
  padding: 2px 10px;
}
.gtm-dropdown > button:hover {
  background-color: rgba(255, 255, 255, 0.10);
}

.gtm-window switch {
  background-color: rgba(255, 255, 255, 0.16);
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 999px;
  min-width: 44px;
  min-height: 24px;
}
.gtm-window switch:checked {
  background-image: linear-gradient(135deg, #9333ea 0%, #8b5cf6 100%);
  border-color: rgba(196, 181, 253, 0.25);
}
.gtm-window switch > slider {
  background-color: #f8f7fb;
  border-radius: 999px;
  margin: 2px;
  min-width: 18px;
  min-height: 18px;
}

.gtm-window scale trough {
  background-color: rgba(255, 255, 255, 0.14);
  border-radius: 999px;
  min-height: 4px;
}
.gtm-window scale highlight {
  background-image: linear-gradient(90deg, #7c3aed 0%, #a78bfa 100%);
  border-radius: 999px;
}
.gtm-window scale slider {
  background-color: #e9e6f2;
  border: 1px solid rgba(0, 0, 0, 0.25);
  min-width: 16px;
  min-height: 16px;
  border-radius: 999px;
  margin: -6px 0;
}

.gtm-font-glyph {
  color: #e8e4f0;
}
.gtm-font-glyph-box {
  border: 1.5px solid #cfcad9;
  color: #e8e4f0;
}

.gtm-segmented {
  background-color: rgba(20, 17, 25, 0.85);
  border: 1px solid rgba(255, 255, 255, 0.08);
}
.gtm-seg-btn {
  color: #b5aec4;
}
.gtm-seg-btn:hover {
  color: #f3f1f7;
}
.gtm-seg-btn.active {
  background-image: linear-gradient(135deg, #8b5cf6 0%, #7c3aed 100%);
  color: #ffffff;
  font-weight: 600;
}

.gtm-window preferencesgroup list.boxed-list {
  background-color: rgba(31, 27, 38, 0.94);
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 12px;
}
.gtm-window preferencesgroup list.boxed-list > row {
  background-color: transparent;
}
.gtm-accent-text {
  color: #a78bfa;
}
"""

_ADAPTIVE_CSS = """
.gtm-sidebar {
  background-color: var(--sidebar-bg-color, @headerbar_bg_color);
  border-right: 1px solid alpha(currentColor, 0.09);
}
.gtm-sidebar-footer {
  border-top: 1px solid alpha(currentColor, 0.09);
}
.gtm-headerbar {
  border-bottom: 1px solid alpha(currentColor, 0.09);
  box-shadow: none;
}
.gtm-plus-btn {
  background-color: alpha(currentColor, 0.07);
  border: 1px solid alpha(currentColor, 0.12);
}
.gtm-nav-btn:hover {
  background-color: alpha(currentColor, 0.06);
}
.gtm-nav-btn.active {
  background-color: alpha(var(--accent-bg-color, @accent_bg_color), 0.18);
  border-color: alpha(var(--accent-bg-color, @accent_bg_color), 0.30);
  font-weight: 600;
}
.gtm-nav-btn.active .gtm-nav-indicator {
  background-color: var(--accent-bg-color, @accent_bg_color);
}
.gtm-sidebar.collapsed .gtm-nav-btn.active {
  border-left: 3px solid var(--accent-bg-color, @accent_bg_color);
}
.gtm-page-subtitle,
.gtm-section-meta,
.gtm-metric-label,
.gtm-card-sub,
.gtm-footer-label {
  opacity: 0.72;
}
.gtm-card,
.gtm-card-compact,
.gtm-panel-group,
.gtm-theme-card,
.gtm-wall-card {
  background-color: var(--card-bg-color, @card_bg_color);
  border: 1px solid alpha(currentColor, 0.11);
}
.gtm-card-active,
.gtm-theme-card.active,
.gtm-wall-card.active {
  border: 1px solid var(--accent-bg-color, @accent_bg_color);
  box-shadow: 0 0 0 1px alpha(var(--accent-bg-color, @accent_bg_color), 0.30);
}
.gtm-inner-card {
  background-color: alpha(currentColor, 0.04);
  border: 1px solid alpha(currentColor, 0.09);
  border-radius: 10px;
  padding: 12px 14px;
}
.gtm-row-sep {
  border-top: 1px solid alpha(currentColor, 0.09);
}
.gtm-col-sep {
  border-left: 1px solid alpha(currentColor, 0.10);
}
.gtm-dropzone-outer {
  background-color: var(--card-bg-color, @card_bg_color);
  border: 1px solid alpha(currentColor, 0.11);
  border-radius: 14px;
  padding: 12px 12px 0 12px;
}
.gtm-dropzone {
  background-color: alpha(currentColor, 0.03);
  border-color: alpha(currentColor, 0.22);
}
.gtm-dropzone:hover,
.gtm-dropzone.drag-over {
  border-color: var(--accent-bg-color, @accent_bg_color);
  background-color: alpha(var(--accent-bg-color, @accent_bg_color), 0.09);
}
.gtm-dropzone-icon,
.gtm-accent-text {
  color: var(--accent-color, @accent_color);
}
.gtm-dropzone-footer {
  border-top: 1px solid alpha(currentColor, 0.09);
}
.gtm-pill {
  background-color: transparent;
  border: 1px solid alpha(currentColor, 0.16);
}
.gtm-pill:hover {
  background-color: alpha(currentColor, 0.07);
}
.gtm-pill.active {
  background-color: alpha(var(--accent-bg-color, @accent_bg_color), 0.20);
  border-color: alpha(var(--accent-bg-color, @accent_bg_color), 0.45);
  font-weight: 600;
}
.gtm-badge-active {
  background-color: alpha(var(--accent-bg-color, @accent_bg_color), 0.20);
  color: var(--accent-color, @accent_color);
  border: 1px solid alpha(var(--accent-bg-color, @accent_bg_color), 0.30);
}
.gtm-badge-tag {
  background-color: alpha(currentColor, 0.09);
  border: 1px solid alpha(currentColor, 0.06);
}
.gtm-btn-primary {
  background-color: var(--accent-bg-color, @accent_bg_color);
  color: var(--accent-fg-color, #ffffff);
}
.gtm-btn-secondary {
  background-color: alpha(currentColor, 0.08);
  border: 1px solid alpha(currentColor, 0.13);
}
.gtm-btn-secondary:hover {
  background-color: alpha(currentColor, 0.14);
}
.gtm-btn-danger-hover:hover {
  background-color: alpha(@destructive_bg_color, 0.20);
  border-color: alpha(@destructive_bg_color, 0.45);
}
.gtm-btn-icon {
  background-color: alpha(currentColor, 0.06);
  border: 1px solid alpha(currentColor, 0.11);
}
.gtm-btn-icon:hover {
  background-color: alpha(currentColor, 0.12);
}
.gtm-btn-trash:hover {
  background-color: alpha(@destructive_bg_color, 0.20);
  border-color: alpha(@destructive_bg_color, 0.40);
}
.gtm-font-glyph-box {
  border: 1.5px solid alpha(currentColor, 0.65);
}
.gtm-segmented {
  background-color: alpha(currentColor, 0.07);
  border: 1px solid alpha(currentColor, 0.09);
}
.gtm-seg-btn.active {
  background-color: var(--accent-bg-color, @accent_bg_color);
  color: var(--accent-fg-color, #ffffff);
  font-weight: 600;
}
"""


def apply_app_theme(mode: str | None = None, persist: bool = False) -> str:
    """Apply 'obsidian', 'dark', 'light', or 'system' styling live to the app."""
    global _ACTIVE_PROVIDER

    chosen = (mode or app_config.get_ui_theme()).strip().lower()
    if chosen not in app_config.VALID_UI_THEMES:
        chosen = app_config.DEFAULT_UI_THEME
    if persist:
        app_config.set_ui_theme(chosen)

    style_mgr = Adw.StyleManager.get_default()
    if chosen == "obsidian":
        style_mgr.set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        css = _SHARED_STRUCTURAL_CSS + "\n" + _OBSIDIAN_CSS
    elif chosen == "dark":
        style_mgr.set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        css = _SHARED_STRUCTURAL_CSS + "\n" + _ADAPTIVE_CSS
    elif chosen == "light":
        style_mgr.set_color_scheme(Adw.ColorScheme.FORCE_LIGHT)
        css = _SHARED_STRUCTURAL_CSS + "\n" + _ADAPTIVE_CSS
    else:
        style_mgr.set_color_scheme(Adw.ColorScheme.DEFAULT)
        css = _SHARED_STRUCTURAL_CSS + "\n" + _ADAPTIVE_CSS

    display = Gdk.Display.get_default()
    if display is not None:
        if _ACTIVE_PROVIDER is not None:
            Gtk.StyleContext.remove_provider_for_display(display, _ACTIVE_PROVIDER)
        provider = Gtk.CssProvider()
        provider.load_from_string(css)
        Gtk.StyleContext.add_provider_for_display(
            display,
            provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )
        _ACTIVE_PROVIDER = provider

    return chosen
