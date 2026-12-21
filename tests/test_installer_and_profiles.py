"""Unit tests for installer GTK4 override, cursor inherits, uninstall cleanup, and profiles."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gnome_theme_manager.core import installer, profiles


class TestInstallerAndProfiles(unittest.TestCase):
    def test_gtk4_override_and_clear(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            fake_gtk4_cfg = tmp_path / "config_gtk4"
            theme_dir = tmp_path / "MyTheme"
            (theme_dir / "gtk-4.0").mkdir(parents=True)
            (theme_dir / "gtk-4.0" / "gtk.css").write_text("window {}", encoding="utf-8")
            (theme_dir / "gtk-4.0" / "gtk-dark.css").write_text("window {}", encoding="utf-8")

            with mock.patch.object(installer, "GTK4_CONFIG_DIR", fake_gtk4_cfg):
                msg = installer.apply_gtk4_override(theme_dir)
                self.assertIn("gtk.css", msg)
                self.assertEqual(installer.get_gtk4_override_theme(), "MyTheme")

                clear_msg = installer.clear_gtk4_override()
                self.assertIn("Cleared", clear_msg)
                self.assertIsNone(installer.get_gtk4_override_theme())

    def test_uninstall_theme_clears_active_gtk4_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            fake_user_themes = tmp_path / "user_themes"
            fake_gtk4_cfg = tmp_path / "config_gtk4"
            theme_dir = fake_user_themes / "ActiveTheme"
            (theme_dir / "gtk-4.0").mkdir(parents=True)
            (theme_dir / "gtk-4.0" / "gtk.css").write_text("window {}", encoding="utf-8")

            with (
                mock.patch.object(installer, "USER_THEMES_DIR", fake_user_themes),
                mock.patch.object(installer, "GTK4_CONFIG_DIR", fake_gtk4_cfg),
            ):
                installer.apply_gtk4_override(theme_dir)
                self.assertEqual(installer.get_gtk4_override_theme(), "ActiveTheme")
                installer.uninstall_user_path(theme_dir)
                self.assertFalse(theme_dir.exists())
                self.assertIsNone(installer.get_gtk4_override_theme())
                self.assertFalse((fake_gtk4_cfg / "gtk.css").exists())

    def test_default_cursor_inherits_write_and_clear(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_legacy_icons = Path(tmp) / "icons"
            with mock.patch.object(installer, "LEGACY_ICONS_DIR", fake_legacy_icons):
                idx = installer.set_default_cursor_inherits("Bibata-Modern-Ice")
                self.assertTrue(idx.is_file())
                content = idx.read_text(encoding="utf-8")
                self.assertIn("Inherits=Bibata-Modern-Ice", content)

                installer.clear_default_cursor_inherits()
                self.assertFalse(idx.exists())

    def test_uninstall_cursor_clears_managed_default_inherits_and_legacy_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            fake_user_icons = tmp_path / "user_icons"
            fake_legacy_icons = tmp_path / "legacy_icons"
            cursor_dir = fake_user_icons / "BibataTest"
            (cursor_dir / "cursors").mkdir(parents=True)
            fake_legacy_icons.mkdir(parents=True)
            legacy_link = fake_legacy_icons / "BibataTest"
            legacy_link.symlink_to(cursor_dir)

            with (
                mock.patch.object(installer, "USER_ICONS_DIR", fake_user_icons),
                mock.patch.object(installer, "LEGACY_ICONS_DIR", fake_legacy_icons),
            ):
                idx = installer.set_default_cursor_inherits("BibataTest")
                self.assertTrue(idx.is_file())
                installer.uninstall_user_path(cursor_dir)
                self.assertFalse(cursor_dir.exists())
                self.assertFalse(idx.exists())
                self.assertFalse(legacy_link.is_symlink())

    def test_parse_flatpak_theming_enabled(self):
        enabled_out = (
            "[Context]\n"
            "filesystems=xdg-data/themes:ro;xdg-data/icons:ro;~/.themes:ro;~/.icons:ro;\n"
        )
        self.assertTrue(installer._parse_flatpak_theming_enabled(enabled_out))

        disabled_out = (
            "[Context]\n"
            "filesystems=!xdg-data/themes;!xdg-data/icons;!~/.themes;!~/.icons;\n"
        )
        self.assertFalse(installer._parse_flatpak_theming_enabled(disabled_out))

        partial_out = "[Context]\nfilesystems=xdg-data/themes:ro;\n"
        self.assertFalse(installer._parse_flatpak_theming_enabled(partial_out))

        self.assertFalse(installer._parse_flatpak_theming_enabled(""))

    def test_curated_extensions_have_no_html_entities(self):
        from gnome_theme_manager.core import extensions

        for ext in extensions.CURATED_EXTENSIONS:
            self.assertNotIn("&amp;", ext.category)
            self.assertNotIn("&amp;", ext.name)
            self.assertNotIn("&amp;", ext.description)

    def test_profile_save_list_delete_and_unknown_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_profiles_dir = Path(tmp) / "profiles"
            with mock.patch.object(profiles, "PROFILES_DIR", fake_profiles_dir):
                prof = profiles.ThemeProfile(
                    name="Nord Dark",
                    gtk_theme="Nordic",
                    icon_theme="Papirus-Dark",
                    color_scheme="prefer-dark",
                )
                saved_path = profiles.save_profile(prof)
                self.assertTrue(saved_path.is_file())

                # Inject an extra unknown key to simulate forward-compatibility
                raw = json.loads(saved_path.read_text(encoding="utf-8"))
                raw["future_field"] = "ignored"
                saved_path.write_text(json.dumps(raw), encoding="utf-8")

                loaded = profiles.load_profile(saved_path)
                self.assertEqual(loaded.name, "Nord Dark")

                listed = profiles.list_profiles()
                self.assertEqual(len(listed), 1)
                self.assertEqual(listed[0][1].name, "Nord Dark")

                profiles.delete_profile(saved_path)
                self.assertEqual(profiles.list_profiles(), [])

    def test_ensure_user_default_captures_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_profiles_dir = Path(tmp) / "profiles"
            with mock.patch.object(profiles, "PROFILES_DIR", fake_profiles_dir):
                with mock.patch.object(
                    profiles,
                    "capture_current_profile",
                    return_value=profiles.ThemeProfile(name="User Default", gtk_theme="Dracula"),
                ):
                    _p, prof1, created1 = profiles.ensure_user_default_profile(force=False)
                    self.assertTrue(created1)
                    self.assertEqual(prof1.gtk_theme, "Dracula")

                # Second call must NOT overwrite existing User Default
                with mock.patch.object(
                    profiles,
                    "capture_current_profile",
                    return_value=profiles.ThemeProfile(name="User Default", gtk_theme="Yaru"),
                ):
                    _p, prof2, created2 = profiles.ensure_user_default_profile(force=False)
                    self.assertFalse(created2)
                    self.assertEqual(prof2.gtk_theme, "Dracula")

                    # With force=True it updates
                    _p, prof3, created3 = profiles.ensure_user_default_profile(force=True)
                    self.assertTrue(created3)
                    self.assertEqual(prof3.gtk_theme, "Yaru")


if __name__ == "__main__":
    unittest.main()
