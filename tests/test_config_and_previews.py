"""Unit tests for app_config, previews, and snapshot/file persistence."""

import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gnome_theme_manager.core import app_config, installer, previews, profiles


class TestAppConfigAndPreviews(unittest.TestCase):
    def test_app_config_defaults_to_obsidian_and_persists(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_dir = Path(tmp) / "cfg"
            fake_file = fake_dir / "settings.json"
            with (
                mock.patch.object(app_config, "CONFIG_DIR", fake_dir),
                mock.patch.object(app_config, "SETTINGS_FILE", fake_file),
            ):
                self.assertEqual(app_config.get_ui_theme(), "obsidian")
                self.assertFalse(app_config.get_sidebar_collapsed())

                app_config.set_ui_theme("light")
                app_config.set_sidebar_collapsed(True)
                self.assertEqual(app_config.get_ui_theme(), "light")
                self.assertTrue(app_config.get_sidebar_collapsed())

                with self.assertRaises(ValueError):
                    app_config.set_ui_theme("neon-invalid")

    def test_theme_palette_resolves_alias_chains(self):
        css = """
        @define-color bg_color #282a36;
        @define-color theme_bg_color @bg_color;
        @define-color purple #bd93f9;
        @define-color theme_selected_bg_color @purple;
        """
        cmap = previews._resolve_color_map(css)
        self.assertEqual(cmap["theme_bg_color"], "#282a36")
        self.assertEqual(cmap["theme_selected_bg_color"], "#bd93f9")

    def test_parse_xcursor_bytes_valid(self):
        w, h = 2, 2
        pixels = bytes([0, 0, 255, 255] * (w * h))
        header = struct.pack("<4sIII", b"Xcur", 16, 0x10000, 1)
        toc = struct.pack("<III", 0xFFFD0002, 24, 28)
        img_hdr = struct.pack("<IIIIIIIII", 36, 0xFFFD0002, 24, 1, w, h, 0, 0, 0)
        raw = header + toc + img_hdr + pixels
        parsed = previews._parse_xcursor_bytes(raw, target_size=24)
        self.assertIsNotNone(parsed)
        pw, ph, ppix = parsed
        self.assertEqual((pw, ph), (2, 2))
        self.assertEqual(ppix, pixels)

    def test_split_pango_font(self):
        self.assertEqual(previews.split_pango_font("Liberation Mono 12"), ("Liberation Mono", "Regular • 12pt"))
        self.assertEqual(previews.split_pango_font("Ubuntu Bold Italic 11"), ("Ubuntu", "Bold Italic • 11pt"))

    def test_persist_wallpaper_copies_external_file_and_survives_delete(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            downloads = tmp_path / "Downloads"
            backgrounds = tmp_path / "backgrounds"
            downloads.mkdir()
            ext_wall = downloads / "sunset.png"
            ext_wall.write_bytes(b"\x89PNGFAKEWALLPAPER")

            with mock.patch.object(installer, "USER_BACKGROUNDS_DIR", backgrounds):
                new_uri = installer.persist_wallpaper_for_profile(ext_wall.as_uri())
                self.assertIn(str(backgrounds.resolve()), new_uri)
                # Delete original downloaded file — persisted copy must still exist!
                ext_wall.unlink()
                persisted = list(backgrounds.glob("sunset*.png"))
                self.assertEqual(len(persisted), 1)
                self.assertEqual(persisted[0].read_bytes(), b"\x89PNGFAKEWALLPAPER")

    def test_copy_tree_replace_same_dir_is_safe_noop(self):
        with tempfile.TemporaryDirectory() as tmp:
            theme = Path(tmp) / "MyTheme"
            theme.mkdir()
            marker = theme / "gtk.css"
            marker.write_text("/* keep */", encoding="utf-8")
            installer._copy_tree_replace(theme, theme)
            self.assertTrue(marker.is_file())
            self.assertEqual(marker.read_text(encoding="utf-8"), "/* keep */")

    def test_materialize_external_symlink_in_user_home(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            fake_home = tmp_path / "home"
            downloads = fake_home / "Downloads"
            dst_theme = fake_home / ".local" / "share" / "themes" / "LinkedTheme"
            downloads.mkdir(parents=True)
            dst_theme.mkdir(parents=True)

            ext_file = downloads / "accent.css"
            ext_file.write_text("* { color: purple; }", encoding="utf-8")
            link = dst_theme / "accent.css"
            link.symlink_to(ext_file)

            with mock.patch("pathlib.Path.home", return_value=fake_home):
                installer._materialize_external_symlinks(dst_theme)

            ext_file.unlink()
            self.assertFalse(link.is_symlink())
            self.assertTrue(link.is_file())
            self.assertEqual(link.read_text(encoding="utf-8"), "* { color: purple; }")

    def test_profile_save_persists_external_wallpaper(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            downloads = tmp_path / "Downloads"
            backgrounds = tmp_path / "backgrounds"
            profiles_dir = tmp_path / "profiles"
            downloads.mkdir()
            ext_wall = downloads / "space.jpg"
            ext_wall.write_bytes(b"FAKEJPG")

            with (
                mock.patch.object(installer, "USER_BACKGROUNDS_DIR", backgrounds),
                mock.patch.object(profiles, "PROFILES_DIR", profiles_dir),
            ):
                prof = profiles.ThemeProfile(name="Space", wallpaper_uri=ext_wall.as_uri())
                saved = profiles.save_profile(prof)
                ext_wall.unlink()
                loaded = profiles.load_profile(saved)
                self.assertIn(str(backgrounds.resolve()), loaded.wallpaper_uri)
                self.assertTrue((backgrounds / "space.jpg").is_file())


if __name__ == "__main__":
    unittest.main()
