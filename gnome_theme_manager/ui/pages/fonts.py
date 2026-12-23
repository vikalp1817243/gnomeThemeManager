"""Fonts & Typography management page matching the Obsidian mockup."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable, Optional

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Pango", "1.0")
from gi.repository import Adw, Gio, GLib, GObject, Gtk, Pango

from ...core import gsettings, installer, previews, scanner
from ..utils import esc
from ..widgets import (
    StepperSlider,
    make_empty_card,
    make_filter_pills,
    make_page_header,
    make_search_entry,
    make_section_header,
)


class _SysFontObject(GObject.Object):
    __gtype_name__ = "GtmSysFontObject"

    def __init__(self, meta: previews.FontMeta):
        super().__init__()
        self.meta = meta


class FontsPage(Gtk.ScrolledWindow):
    """Configure system typefaces, scaling factor, user font packs, and browse system fonts."""

    def __init__(
        self,
        on_toast: Callable[[str], None],
        on_refresh_all: Callable[[], None],
        get_parent_window: Callable[[], Gtk.Window],
        on_install_file: Optional[Callable[[Path], None]] = None,
        defer_refresh: bool = False,
    ):
        super().__init__()
        self.on_toast = on_toast
        self.on_refresh_all = on_refresh_all
        self.get_parent_window = get_parent_window
        self.on_install_file = on_install_file
        self._filter = "all"
        self._query = ""
        self._user_packs: list[previews.FontMeta] = []
        self._sys_fonts: list[previews.FontMeta] = []
        self._load_gen = 0

        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        clamp = Adw.Clamp()
        clamp.set_maximum_size(1020)
        clamp.set_margin_top(26)
        clamp.set_margin_bottom(36)
        clamp.set_margin_start(28)
        clamp.set_margin_end(28)
        self.set_child(clamp)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20)
        clamp.set_child(root)

        search = make_search_entry("Search fonts...", self._on_search_changed)
        root.append(
            make_page_header(
                "Fonts & Typography",
                "Configure system typefaces and manage installed font packs",
                right_widget=search,
            )
        )

        pills, _set_active = make_filter_pills(
            [
                ("all", "All"),
                ("system", "System Fonts"),
                ("user", "User Installed"),
                ("mono", "Monospace"),
                ("variable", "Variable Fonts"),
            ],
            on_select=self._on_filter_changed,
            initial="all",
        )
        root.append(pills)

        # ------------------------------------------------------------------
        # System Typography Card
        # ------------------------------------------------------------------
        self.sys_typo_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.sys_typo_card.add_css_class("gtm-card")
        self.sys_typo_card.set_margin_bottom(4)

        typo_hdr = Gtk.Label(label="System Typography")
        typo_hdr.set_xalign(0)
        typo_hdr.add_css_class("gtm-section-title")
        typo_hdr.set_margin_bottom(10)
        self.sys_typo_card.append(typo_hdr)

        self.iface_widgets = self._build_font_row(
            glyph="Aa",
            boxed_glyph=False,
            title="Interface Font",
            setter=gsettings.set_interface_font,
            getter=gsettings.get_interface_font,
            first=True,
        )
        self.doc_widgets = self._build_font_row(
            glyph="Aa",
            boxed_glyph=False,
            title="Document Font",
            setter=gsettings.set_document_font,
            getter=gsettings.get_document_font,
            first=False,
        )
        self.mono_widgets = self._build_font_row(
            glyph=">_",
            boxed_glyph=True,
            title="Monospace Font",
            setter=gsettings.set_monospace_font,
            getter=gsettings.get_monospace_font,
            first=False,
        )

        # Text Scaling Factor row
        scale_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        scale_row.add_css_class("gtm-row-sep")
        scale_row.set_margin_top(6)
        scale_row.set_margin_bottom(2)
        s_inner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        s_inner.set_margin_top(12)
        s_inner.set_margin_bottom(4)
        s_inner.set_hexpand(True)

        sc_glyph = Gtk.Label(label="A A")
        sc_glyph.add_css_class("gtm-font-glyph")
        sc_glyph.set_width_chars(3)
        sc_glyph.set_valign(Gtk.Align.CENTER)
        s_inner.append(sc_glyph)

        sc_text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        sc_text.set_hexpand(True)
        sc_text.set_valign(Gtk.Align.CENTER)
        sc_t = Gtk.Label(label="Text Scaling Factor")
        sc_t.set_xalign(0)
        sc_t.add_css_class("gtm-card-title")
        sc_text.append(sc_t)
        sc_sub = Gtk.Label(label="Adjust global typography scaling")
        sc_sub.set_xalign(0)
        sc_sub.add_css_class("gtm-card-sub")
        sc_text.append(sc_sub)
        s_inner.append(sc_text)

        self.scale_slider = StepperSlider(
            min_val=0.75,
            max_val=2.0,
            step=0.05,
            value=1.0,
            fmt_fn=lambda v: f"{v:.2f}",
            on_commit=self._on_scale_changed,
            debounce_ms=110,
        )
        s_inner.append(self.scale_slider)
        scale_row.append(s_inner)
        self.sys_typo_card.append(scale_row)
        root.append(self.sys_typo_card)

        # ------------------------------------------------------------------
        # User-Installed Font Packs
        # ------------------------------------------------------------------
        self.user_section = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        hdr_right = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.pack_count_lbl = Gtk.Label(label="0 packs")
        self.pack_count_lbl.add_css_class("gtm-section-meta")
        self.pack_count_lbl.set_valign(Gtk.Align.CENTER)
        hdr_right.append(self.pack_count_lbl)

        install_font_btn = Gtk.Button(label="+ Install Font")
        install_font_btn.add_css_class("gtm-btn-secondary")
        install_font_btn.connect("clicked", lambda *_: self._pick_font_file())
        hdr_right.append(install_font_btn)

        self.user_section.append(make_section_header("User-Installed Font Packs", right_widget=hdr_right))
        self.user_list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.user_section.append(self.user_list_box)
        root.append(self.user_section)

        # ------------------------------------------------------------------
        # System Fonts (virtualized Gtk.ListView — fast even with 500+ fonts)
        # ------------------------------------------------------------------
        self.sys_list_section = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.sys_count_lbl = Gtk.Label(label="")
        self.sys_count_lbl.add_css_class("gtm-section-meta")
        self.sys_list_section.append(make_section_header("Installed System Fonts", right_widget=self.sys_count_lbl))

        self._sys_store = Gio.ListStore.new(_SysFontObject)
        sel = Gtk.NoSelection.new(self._sys_store)
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", self._sys_row_setup)
        factory.connect("bind", self._sys_row_bind)

        sys_view = Gtk.ListView.new(sel, factory)
        sys_view.add_css_class("gtm-card")
        sys_scroll = Gtk.ScrolledWindow()
        sys_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sys_scroll.set_min_content_height(320)
        sys_scroll.set_child(sys_view)
        self.sys_list_section.append(sys_scroll)
        root.append(self.sys_list_section)

        if not defer_refresh:
            self.refresh()

    def _build_font_row(
        self,
        glyph: str,
        boxed_glyph: bool,
        title: str,
        setter: Callable[[str], None],
        getter: Callable[[], str],
        first: bool,
    ) -> dict[str, Gtk.Widget]:
        wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        if not first:
            wrap.add_css_class("gtm-row-sep")

        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        row.set_margin_top(12)
        row.set_margin_bottom(12)

        g_lbl = Gtk.Label(label=glyph)
        g_lbl.set_valign(Gtk.Align.CENTER)
        g_lbl.set_halign(Gtk.Align.CENTER)
        if boxed_glyph:
            g_lbl.add_css_class("gtm-font-glyph-box")
        else:
            g_lbl.add_css_class("gtm-font-glyph")
            g_lbl.set_width_chars(3)
        row.append(g_lbl)

        t_lbl = Gtk.Label(label=title)
        t_lbl.set_xalign(0)
        t_lbl.set_hexpand(True)
        t_lbl.add_css_class("gtm-card-title")
        row.append(t_lbl)

        meta_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        meta_box.set_size_request(150, -1)
        meta_box.set_valign(Gtk.Align.CENTER)
        fam_lbl = Gtk.Label(label="Default")
        fam_lbl.set_xalign(0)
        fam_lbl.set_ellipsize(3)
        fam_lbl.add_css_class("gtm-card-title")
        meta_box.append(fam_lbl)

        style_lbl = Gtk.Label(label="Regular")
        style_lbl.set_xalign(0)
        style_lbl.add_css_class("gtm-card-sub")
        meta_box.append(style_lbl)
        row.append(meta_box)

        sample_lbl = Gtk.Label(label="Aa Bb Cc 123")
        sample_lbl.set_size_request(140, -1)
        sample_lbl.set_xalign(1.0)
        sample_lbl.set_ellipsize(3)
        sample_lbl.set_valign(Gtk.Align.CENTER)
        row.append(sample_lbl)

        edit_btn = Gtk.Button.new_from_icon_name("document-edit-symbolic")
        edit_btn.add_css_class("gtm-btn-icon")
        edit_btn.set_tooltip_text(f"Choose {title}")
        edit_btn.set_valign(Gtk.Align.CENTER)
        edit_btn.connect("clicked", lambda *_: self._open_font_dialog(title, getter(), setter))
        row.append(edit_btn)

        wrap.append(row)
        self.sys_typo_card.append(wrap)
        return {"fam": fam_lbl, "style": style_lbl, "sample": sample_lbl}

    def _set_font_preview(self, widgets: dict[str, Gtk.Widget], font_str: str) -> None:
        fam, meta = previews.split_pango_font(font_str)
        widgets["fam"].set_text(fam)
        widgets["style"].set_text(meta)
        sample: Gtk.Label = widgets["sample"]  # type: ignore[assignment]
        attrs = Pango.AttrList()
        try:
            desc = Pango.FontDescription.from_string(font_str or "Sans 11")
            # Cap preview size so giant fonts don't break row height
            if desc.get_size_is_absolute():
                if desc.get_size() > 16 * Pango.SCALE:
                    desc.set_absolute_size(14 * Pango.SCALE)
            elif desc.get_size() > 14 * Pango.SCALE:
                desc.set_size(13 * Pango.SCALE)
            attrs.insert(Pango.attr_font_desc_new(desc))
        except Exception:
            pass
        sample.set_attributes(attrs)

    def _open_font_dialog(self, title: str, current: str, setter: Callable[[str], None]) -> None:
        dialog = Gtk.FontDialog()
        dialog.set_title(f"Select {title}")
        init_desc = Pango.FontDescription.from_string(current) if current else None
        dialog.choose_font(
            self.get_parent_window(),
            init_desc,
            None,
            lambda d, res: self._on_font_chosen(d, res, title, setter),
        )

    def _on_font_chosen(self, dialog: Gtk.FontDialog, res: Gio.AsyncResult, title: str, setter: Callable[[str], None]) -> None:
        try:
            desc = dialog.choose_font_finish(res)
            if desc is not None:
                val = desc.to_string()
                setter(val)
                self.on_toast(f"{title} set to '{val}'")
                self.refresh()
        except Exception:
            pass

    def _pick_font_file(self) -> None:
        dialog = Gtk.FileDialog()
        dialog.set_title("Select Font File or Archive")
        flt = Gtk.FileFilter()
        flt.set_name("Fonts & Archives")
        for pat in ("*.ttf", "*.otf", "*.ttc", "*.zip", "*.tar.gz", "*.tar.xz", "*.tar.zst", "*.7z"):
            flt.add_pattern(pat)
        store = Gio.ListStore.new(Gtk.FileFilter)
        store.append(flt)
        dialog.set_filters(store)
        dialog.open(self.get_parent_window(), None, self._on_font_file_picked)

    def _on_font_file_picked(self, dialog: Gtk.FileDialog, res: Gio.AsyncResult) -> None:
        try:
            gfile = dialog.open_finish(res)
            if gfile and gfile.get_path():
                p = Path(gfile.get_path())
                if self.on_install_file is not None:
                    self.on_install_file(p)
        except Exception:
            pass

    def _on_scale_changed(self, value: float) -> None:
        try:
            gsettings.set_text_scaling(value)
            self.on_toast(f"Text scaling set to {value:.2f}")
        except Exception as exc:
            self.on_toast(f"Error: {exc}")

    def _on_search_changed(self, text: str) -> None:
        self._query = text.strip().lower()
        self._render_lists()

    def _on_filter_changed(self, key: str) -> None:
        self._filter = key
        if key in ("system", "mono", "variable") and not self._sys_fonts:
            self._load_sys_fonts_async()
        self._render_lists()

    def refresh(self) -> None:
        self._load_gen += 1
        gen = self._load_gen

        self._set_font_preview(self.iface_widgets, gsettings.get_interface_font())
        self._set_font_preview(self.doc_widgets, gsettings.get_document_font())
        self._set_font_preview(self.mono_widgets, gsettings.get_monospace_font())
        self.scale_slider.set_value_silent(gsettings.get_text_scaling())

        raw_items = scanner.scan_user_font_folders()
        # Show instant placeholder list, then enrich via fc-query asynchronously
        self._user_packs = [
            previews.FontMeta(
                name=p.stem if p.is_file() else p.name,
                family=p.stem if p.is_file() else p.name,
                style="Font file",
                is_variable="variable" in p.name.lower(),
                is_monospace="mono" in p.name.lower(),
                file_count=1,
                path=p,
            )
            for p in raw_items
        ]
        self._render_lists()

        def worker():
            enriched = previews.inspect_user_font_packs(raw_items)
            sys_meta = previews.scan_system_fonts_meta() if self._filter in ("system", "mono", "variable") or self._query else self._sys_fonts

            def _apply():
                if gen != self._load_gen:
                    return False
                self._user_packs = enriched
                if sys_meta:
                    self._sys_fonts = sys_meta
                self._render_lists()
                return False

            GLib.idle_add(_apply)

        threading.Thread(target=worker, daemon=True).start()

    def _load_sys_fonts_async(self) -> None:
        gen = self._load_gen

        def worker():
            meta = previews.scan_system_fonts_meta()

            def _apply():
                if gen != self._load_gen:
                    return False
                self._sys_fonts = meta
                self._render_lists()
                return False

            GLib.idle_add(_apply)

        threading.Thread(target=worker, daemon=True).start()

    def _matches_meta(self, meta: previews.FontMeta) -> bool:
        if self._query and self._query not in meta.name.lower() and self._query not in meta.family.lower():
            return False
        if self._filter == "mono":
            return meta.is_monospace
        if self._filter == "variable":
            return meta.is_variable
        return True

    def _render_lists(self) -> None:
        # Clear user packs
        while (c := self.user_list_box.get_first_child()) is not None:
            self.user_list_box.remove(c)

        show_typo = self._filter in ("all", "system", "mono", "variable") and not self._query
        self.sys_typo_card.set_visible(show_typo)

        show_user = self._filter in ("all", "user", "mono", "variable")
        self.user_section.set_visible(show_user)

        if show_user:
            user_filtered = [m for m in self._user_packs if self._matches_meta(m)]
            self.pack_count_lbl.set_text(
                f"{len(user_filtered)} pack" if len(user_filtered) == 1 else f"{len(user_filtered)} packs"
            )
            if not user_filtered:
                self.user_list_box.append(
                    make_empty_card(
                        "No matching user font packs",
                        "Click '+ Install Font' above or drop .ttf/.otf files on Overview.",
                    )
                )
            else:
                for meta in user_filtered:
                    self.user_list_box.append(self._build_user_pack_row(meta))

        show_sys = self._filter in ("system", "mono", "variable") or bool(self._query)
        self.sys_list_section.set_visible(show_sys)
        if show_sys:
            if not self._sys_fonts:
                self._load_sys_fonts_async()
                self.sys_count_lbl.set_text("Loading...")
                self._sys_store.remove_all()
            else:
                sys_filtered = [m for m in self._sys_fonts if self._matches_meta(m)]
                self.sys_count_lbl.set_text(f"{len(sys_filtered)} families")
                self._sys_store.splice(0, self._sys_store.get_n_items(), [_SysFontObject(m) for m in sys_filtered])

    def _build_user_pack_row(self, meta: previews.FontMeta) -> Gtk.Box:
        card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        card.add_css_class("gtm-card-compact")

        g_lbl = Gtk.Label(label="Aa")
        g_lbl.add_css_class("gtm-font-glyph")
        g_lbl.set_width_chars(3)
        g_lbl.set_valign(Gtk.Align.CENTER)
        card.append(g_lbl)

        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        info.set_hexpand(True)
        info.set_valign(Gtk.Align.CENTER)

        t_lbl = Gtk.Label(label=esc(meta.name))
        t_lbl.set_use_markup(True)
        t_lbl.set_xalign(0)
        t_lbl.set_ellipsize(3)
        t_lbl.add_css_class("gtm-card-title")
        info.append(t_lbl)

        file_txt = f"{meta.file_count} font file" if meta.file_count == 1 else f"{meta.file_count} font files"
        sub = meta.style if meta.is_variable else f"{meta.style} • {file_txt}"
        s_lbl = Gtk.Label(label=esc(sub))
        s_lbl.set_use_markup(True)
        s_lbl.set_xalign(0)
        s_lbl.add_css_class("gtm-card-sub")
        info.append(s_lbl)
        card.append(info)

        if meta.path is not None:
            del_btn = Gtk.Button.new_from_icon_name("user-trash-symbolic")
            del_btn.add_css_class("gtm-btn-icon")
            del_btn.add_css_class("gtm-btn-trash")
            del_btn.set_tooltip_text("Remove font pack")
            del_btn.set_valign(Gtk.Align.CENTER)
            del_btn.connect("clicked", lambda _b, p=meta.path: self._delete_user_item(p))
            card.append(del_btn)

        return card

    # Virtualized system font row factory
    def _sys_row_setup(self, _factory, list_item: Gtk.ListItem) -> None:
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        row.set_margin_top(8)
        row.set_margin_bottom(8)
        row.set_margin_start(12)
        row.set_margin_end(12)

        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        info.set_hexpand(True)
        fam = Gtk.Label()
        fam.set_xalign(0)
        fam.set_ellipsize(3)
        fam.add_css_class("gtm-card-title")
        sub = Gtk.Label()
        sub.set_xalign(0)
        sub.add_css_class("gtm-card-sub")
        info.append(fam)
        info.append(sub)
        row.append(info)

        sample = Gtk.Label(label="Aa Bb Cc 123")
        sample.set_size_request(140, -1)
        sample.set_xalign(1.0)
        sample.set_ellipsize(3)
        row.append(sample)

        menu_btn = Gtk.MenuButton()
        menu_btn.set_label("Use as")
        menu_btn.add_css_class("gtm-btn-secondary")
        row.append(menu_btn)

        list_item.set_child(row)

    def _sys_row_bind(self, _factory, list_item: Gtk.ListItem) -> None:
        obj: _SysFontObject = list_item.get_item()
        meta = obj.meta
        row: Gtk.Box = list_item.get_child()
        info = row.get_first_child()
        fam = info.get_first_child()
        sub = fam.get_next_sibling()
        sample = info.get_next_sibling()
        menu_btn = sample.get_next_sibling()

        fam.set_text(meta.family)
        tags = [meta.style]
        if meta.is_monospace:
            tags.append("Monospace")
        sub.set_text(" • ".join(tags))

        attrs = Pango.AttrList()
        try:
            attrs.insert(Pango.attr_font_desc_new(Pango.FontDescription.from_string(f"{meta.family} 11")))
        except Exception:
            pass
        sample.set_attributes(attrs)

        pop = Gtk.Popover()
        pbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        pbox.set_margin_top(6)
        pbox.set_margin_bottom(6)
        pbox.set_margin_start(6)
        pbox.set_margin_end(6)
        targets = [
            ("Interface Font (11pt)", f"{meta.family} 11", gsettings.set_interface_font),
            ("Document Font (11pt)", f"{meta.family} 11", gsettings.set_document_font),
            ("Monospace Font (11pt)", f"{meta.family} 11", gsettings.set_monospace_font),
        ]
        for label, val, fn in targets:
            b = Gtk.Button(label=label)
            b.add_css_class("flat")
            b.connect("clicked", lambda _b, v=val, s=fn, p=pop: (p.popdown(), self._apply_quick_font(v, s)))
            pbox.append(b)
        pop.set_child(pbox)
        menu_btn.set_popover(pop)

    def _apply_quick_font(self, val: str, setter: Callable[[str], None]) -> None:
        try:
            setter(val)
            self.on_toast(f"Font set to '{val}'")
            self.refresh()
        except Exception as exc:
            self.on_toast(f"Failed to set font: {exc}")

    def _delete_user_item(self, path: Path) -> None:
        dialog = Adw.AlertDialog()
        dialog.set_heading(f"Remove '{path.name}'?")
        dialog.set_body(f"This permanently deletes {path}.")
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("delete", "Remove")
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")
        dialog.connect("response", lambda _d, r: self._confirm_delete(r, path))
        dialog.present(self.get_root())

    def _confirm_delete(self, response: str, path: Path) -> None:
        if response != "delete":
            return
        try:
            installer.uninstall_user_path(path)
            self.on_toast(f"Removed '{path.name}'")
            self.on_refresh_all()
        except Exception as exc:
            self.on_toast(f"Delete failed: {exc}")
