"""Unit tests for smart asset detection and archive extraction."""

import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

from gnome_theme_manager.core.detector import AssetType, DetectionSession


class TestDetector(unittest.TestCase):
    def test_detect_gtk_theme_from_tar_gz(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            src = tmp_path / "src" / "MyCoolTheme"
            (src / "gtk-3.0").mkdir(parents=True)
            (src / "gtk-4.0").mkdir(parents=True)
            (src / "gnome-shell").mkdir(parents=True)
            (src / "gtk-3.0" / "gtk.css").write_text("/* css */", encoding="utf-8")

            archive = tmp_path / "MyCoolTheme.tar.gz"
            with tarfile.open(archive, "w:gz") as tf:
                tf.add(src, arcname="MyCoolTheme-main/MyCoolTheme")

            with DetectionSession(archive) as session:
                self.assertEqual(len(session.assets), 1)
                asset = session.assets[0]
                self.assertEqual(asset.name, "MyCoolTheme")
                self.assertEqual(asset.asset_type, AssetType.GTK_THEME)
                self.assertTrue(asset.has_gtk3)
                self.assertTrue(asset.has_gtk4)
                self.assertTrue(asset.has_shell)

    def test_detect_icon_theme_from_zip(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            src = tmp_path / "PapirusTest"
            (src / "48x48" / "apps").mkdir(parents=True)
            (src / "index.theme").write_text(
                "[Icon Theme]\nName=Papirus Test\nDirectories=48x48/apps\n",
                encoding="utf-8",
            )

            archive = tmp_path / "PapirusTest.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                for p in src.rglob("*"):
                    zf.write(p, arcname=str(p.relative_to(tmp_path)))

            with DetectionSession(archive) as session:
                self.assertEqual(len(session.assets), 1)
                self.assertEqual(session.assets[0].asset_type, AssetType.ICON_THEME)
                self.assertEqual(session.assets[0].name, "PapirusTest")

    def test_detect_cursor_theme(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cur = tmp_path / "BibataCursor"
            (cur / "cursors").mkdir(parents=True)
            (cur / "cursors" / "left_ptr").write_bytes(b"Xcur")

            with DetectionSession(cur) as session:
                self.assertEqual(len(session.assets), 1)
                self.assertEqual(session.assets[0].asset_type, AssetType.CURSOR_THEME)

    def test_detect_font_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            font = Path(tmp) / "Inter-Regular.ttf"
            font.write_bytes(b"TTFDATA")
            with DetectionSession(font) as session:
                self.assertEqual(len(session.assets), 1)
                self.assertEqual(session.assets[0].asset_type, AssetType.FONT)

    def test_detect_wallpaper_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            img = Path(tmp) / "ubuntu-dark.png"
            img.write_bytes(b"\x89PNG")
            with DetectionSession(img) as session:
                self.assertEqual(len(session.assets), 1)
                self.assertEqual(session.assets[0].asset_type, AssetType.WALLPAPER)

    def test_font_archive_preserves_archive_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            archive = tmp_path / "JetBrainsMono.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr("JetBrainsMono-Regular.ttf", b"TTFDATA")
                zf.writestr("JetBrainsMono-Bold.ttf", b"TTFDATA")

            with DetectionSession(archive) as session:
                self.assertEqual(len(session.assets), 1)
                self.assertEqual(session.assets[0].asset_type, AssetType.FONT)
                self.assertEqual(session.assets[0].name, "JetBrainsMono")
                self.assertEqual(len(session.assets[0].extra_files), 2)

    def test_zip_rejects_path_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            archive = tmp_path / "evil.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr("../../outside.txt", b"bad")

            with self.assertRaises(ValueError):
                with DetectionSession(archive):
                    pass

    def test_zip_rejects_symlinks(self):
        import stat
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            archive = tmp_path / "symlink.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                zi = zipfile.ZipInfo("Theme/link")
                zi.external_attr = (stat.S_IFLNK | 0o777) << 16
                zf.writestr(zi, "/etc/passwd")

            with self.assertRaises(ValueError):
                with DetectionSession(archive):
                    pass

    def test_tar_zst_rejects_oversized_archive(self):
        import subprocess
        from unittest import mock
        from gnome_theme_manager.core import detector

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            archive = tmp_path / "bomb.tar.zst"
            archive.write_bytes(b"fake")
            extract_dir = tmp_path / "out"
            extract_dir.mkdir()
            oversized = detector.MAX_EXTRACTED_BYTES + 1
            fake_list = subprocess.CompletedProcess(
                args=[],
                returncode=0,
                stdout=f"-rw-r--r-- root/root {oversized} 2026-01-01 00:00 theme/big.bin\n",
                stderr="",
            )
            with (
                mock.patch("shutil.which", return_value="/usr/bin/fake"),
                mock.patch("subprocess.run", return_value=fake_list) as run_mock,
            ):
                with self.assertRaises(ValueError):
                    detector.extract_archive(archive, extract_dir)
                self.assertEqual(run_mock.call_count, 1)


if __name__ == "__main__":
    unittest.main()
