"""Reusable styled GTK4/Libadwaita widgets matching the Obsidian design language."""

from __future__ import annotations

from typing import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk

from ..core.previews import ThemePalette
from .utils import esc


def _hex_to_rgb(hx: str) -> tuple[float, float, float]:
    h = hx.lstrip("#")
    if len(h) != 6:
        return (0.2, 0.2, 0.25)
    return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0)


def _rounded_rect(cr, x: float, y: float, w: float, h: float, r: float) -> None:
    import math

    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def make_theme_swatch(
    palette: ThemePalette,
    width: int = 56,
    height: int = 44,
    is_shell: bool = False,
) -> Gtk.DrawingArea:
    """Draw a miniature rounded window/shell preview swatch with 3 palette dots."""
    area = Gtk.DrawingArea()
    area.set_content_width(width)
    area.set_content_height(height)
    area.set_valign(Gtk.Align.CENTER)
    area.add_css_class("gtm-swatch-frame")

    def _draw(_area, cr, w: int, h: int) -> None:
        r = 7.0
        cr.save()
        _rounded_rect(cr, 0.5, 0.5, w - 1, h - 1, r)
        cr.clip()

        # Body background
        br, bg, bb = _hex_to_rgb(palette.bg)
        cr.set_source_rgb(br, bg, bb)
        cr.rectangle(0, 0, w, h)
        cr.fill()

        # Top header bar / shell strip
        hr, hg, hb = _hex_to_rgb(palette.header if not is_shell else palette.accent)
        bar_h = h * (0.42 if is_shell else 0.34)
        cr.set_source_rgb(hr, hg, hb)
        cr.rectangle(0, 0, w, bar_h)
        cr.fill()

        # Subtle separator line under header
        cr.set_source_rgba(1, 1, 1, 0.08 if not palette.is_light else 0.25)
        cr.rectangle(0, bar_h, w, 1)
        cr.fill()

        # 3 circular swatch dots along bottom
        dot_r = max(3.5, min(w, h) * 0.115)
        spacing = dot_r * 2.75
        cy = h * 0.72
        start_x = (w / 2.0) - spacing
        for i, col_hex in enumerate(palette.dots[:3]):
            dr, dg, db = _hex_to_rgb(col_hex)
            cx = start_x + i * spacing
            cr.set_source_rgb(dr, dg, db)
            cr.arc(cx, cy, dot_r, 0, 6.283185307179586)
            cr.fill()

        cr.restore()

        # Outer border stroke
        _rounded_rect(cr, 0.5, 0.5, w - 1, h - 1, r)
        cr.set_source_rgba(1, 1, 1, 0.14 if not palette.is_light else 0.22)
        cr.set_line_width(1.0)
        cr.stroke()

    area.set_draw_func(_draw)
    return area


def make_page_header(
    title: str,
    subtitle: str,
    right_widget: Gtk.Widget | None = None,
) -> Gtk.Box:
    """Create a standard top-of-page heading with subtitle and optional right-side controls."""
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
    row.set_valign(Gtk.Align.START)

    left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    left.set_hexpand(True)

    lbl_title = Gtk.Label(label=title)
    lbl_title.set_xalign(0)
    lbl_title.add_css_class("gtm-page-title")
    left.append(lbl_title)

    lbl_sub = Gtk.Label(label=subtitle)
    lbl_sub.set_xalign(0)
    lbl_sub.set_wrap(True)
    lbl_sub.add_css_class("gtm-page-subtitle")
    left.append(lbl_sub)

    row.append(left)

    if right_widget is not None:
        right_widget.set_valign(Gtk.Align.CENTER)
        row.append(right_widget)

    return row


def make_filter_pills(
    options: list[tuple[str, str]],
    on_select: Callable[[str], None],
    initial: str = "all",
) -> tuple[Gtk.Widget, Callable[[str], None]]:
    """Create a wrapping row of pill filter buttons; returns (widget, set_active_fn)."""
    wrap = Adw.WrapBox()
    wrap.set_child_spacing(8)
    wrap.set_line_spacing(8)
    wrap.set_align(0.0)

    buttons: dict[str, Gtk.Button] = {}

    def _set_active(key: str) -> None:
        for k, b in buttons.items():
            if k == key:
                b.add_css_class("active")
            else:
                b.remove_css_class("active")

    for key, label in options:
        btn = Gtk.Button(label=label)
        btn.add_css_class("gtm-pill")
        if key == initial:
            btn.add_css_class("active")

        def _clicked(_b, k=key):
            _set_active(k)
            on_select(k)

        btn.connect("clicked", _clicked)
        buttons[key] = btn
        wrap.append(btn)

    return wrap, _set_active


def make_badge(text: str, active: bool = False) -> Gtk.Label:
    """Create a compact pill badge (tag or active checkmark pill)."""
    lbl = Gtk.Label(label=f"✓ {text}" if active else text)
    lbl.set_valign(Gtk.Align.CENTER)
    lbl.add_css_class("gtm-badge-active" if active else "gtm-badge-tag")
    return lbl


def make_search_entry(placeholder: str, on_changed: Callable[[str], None]) -> Gtk.SearchEntry:
    entry = Gtk.SearchEntry()
    entry.set_placeholder_text(placeholder)
    entry.add_css_class("gtm-search")
    entry.connect("search-changed", lambda e: on_changed(e.get_text()))
    return entry


def make_accent_dot(hex_color: str, size: int = 11) -> Gtk.DrawingArea:
    dot = Gtk.DrawingArea()
    dot.set_content_width(size)
    dot.set_content_height(size)
    dot.set_valign(Gtk.Align.CENTER)

    def _draw(_a, cr, w: int, h: int) -> None:
        r, g, b = _hex_to_rgb(hex_color)
        cr.set_source_rgb(r, g, b)
        cr.arc(w / 2.0, h / 2.0, min(w, h) / 2.0, 0, 6.283185307179586)
        cr.fill()

    dot.set_draw_func(_draw)
    return dot


class StepperSlider(Gtk.Box):
    """Horizontal slider with numeric value label and -/+ stepper buttons (debounced)."""

    def __init__(
        self,
        min_val: float,
        max_val: float,
        step: float,
        value: float,
        fmt_fn: Callable[[float], str],
        on_commit: Callable[[float], None],
        label_prefix: str = "",
        debounce_ms: int = 100,
    ):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.set_valign(Gtk.Align.CENTER)
        self._step = step
        self._min = min_val
        self._max = max_val
        self._fmt_fn = fmt_fn
        self._on_commit = on_commit
        self._debounce_ms = debounce_ms
        self._timer_id = 0
        self._blocked = False

        if label_prefix:
            self._val_lbl = Gtk.Label()
            self._val_lbl.add_css_class("gtm-card-sub")
            self._val_lbl.set_xalign(0.0)
            self.append(self._val_lbl)
            self._prefix = label_prefix
            self._value_after_slider = False
        else:
            self._prefix = ""
            self._val_lbl = Gtk.Label()
            self._val_lbl.add_css_class("gtm-card-title")
            self._val_lbl.set_width_chars(5)
            self._value_after_slider = True

        self._adj = Gtk.Adjustment(value=value, lower=min_val, upper=max_val, step_increment=step, page_increment=step * 2)
        self._scale = Gtk.Scale(orientation=Gtk.Orientation.HORIZONTAL, adjustment=self._adj)
        self._scale.set_draw_value(False)
        self._scale.set_hexpand(True)
        self._scale.set_size_request(76, -1)
        self._scale.connect("value-changed", self._on_value_changed)
        self.append(self._scale)

        if self._value_after_slider:
            self.append(self._val_lbl)

        btn_group = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        minus_btn = Gtk.Button.new_from_icon_name("list-remove-symbolic")
        minus_btn.add_css_class("gtm-btn-icon")
        minus_btn.set_tooltip_text("Decrease")
        minus_btn.connect("clicked", lambda *_: self._nudge(-step))
        btn_group.append(minus_btn)

        plus_btn = Gtk.Button.new_from_icon_name("list-add-symbolic")
        plus_btn.add_css_class("gtm-btn-icon")
        plus_btn.set_tooltip_text("Increase")
        plus_btn.connect("clicked", lambda *_: self._nudge(step))
        btn_group.append(plus_btn)
        self.append(btn_group)

        self._update_label(value)
        self.connect("destroy", self._cancel_timer)

    def _update_label(self, val: float) -> None:
        self._val_lbl.set_text(f"{self._prefix}{self._fmt_fn(val)}")

    def set_value_silent(self, val: float) -> None:
        self._cancel_timer()
        self._blocked = True
        clamped = max(self._min, min(self._max, val))
        self._adj.set_value(clamped)
        self._update_label(clamped)
        self._blocked = False

    def _nudge(self, delta: float) -> None:
        raw = self._adj.get_value() + delta
        snapped = round(raw / self._step) * self._step
        clamped = max(self._min, min(self._max, snapped))
        self._adj.set_value(clamped)

    def _cancel_timer(self, *_args) -> None:
        if self._timer_id:
            GLib.source_remove(self._timer_id)
            self._timer_id = 0

    def _on_value_changed(self, _scale: Gtk.Scale) -> None:
        val = round(self._adj.get_value() / self._step) * self._step
        val = max(self._min, min(self._max, val))
        self._update_label(val)
        if self._blocked:
            return
        self._cancel_timer()
        self._timer_id = GLib.timeout_add(self._debounce_ms, self._fire_commit, val)

    def _fire_commit(self, val: float) -> bool:
        self._timer_id = 0
        self._on_commit(val)
        return False


def make_section_header(title: str, subtitle: str = "", right_widget: Gtk.Widget | None = None) -> Gtk.Box:
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    left.set_hexpand(True)

    t = Gtk.Label(label=title)
    t.set_xalign(0)
    t.set_wrap(True)
    t.add_css_class("gtm-section-title")
    left.append(t)

    if subtitle:
        s = Gtk.Label(label=subtitle)
        s.set_xalign(0)
        s.set_wrap(True)
        s.add_css_class("gtm-section-meta")
        left.append(s)

    row.append(left)
    if right_widget is not None:
        right_widget.set_valign(Gtk.Align.CENTER)
        row.append(right_widget)
    return row


def make_empty_card(title: str, subtitle: str = "") -> Gtk.Box:
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    box.add_css_class("gtm-card")
    t = Gtk.Label(label=esc(title))
    t.set_use_markup(True)
    t.set_xalign(0)
    t.add_css_class("gtm-card-title")
    box.append(t)
    if subtitle:
        s = Gtk.Label(label=esc(subtitle))
        s.set_use_markup(True)
        s.set_xalign(0)
        s.set_wrap(True)
        s.add_css_class("gtm-card-sub")
        box.append(s)
    return box
