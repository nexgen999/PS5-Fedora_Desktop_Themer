"""Tests du backend (sans GTK) : installation, désinstallation, API, mises à jour."""

from __future__ import annotations

import hashlib
import io
import json
import sys
import tarfile
import tempfile
import unittest
import urllib.error
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fedora_theme_studio import __version__, installer, updater  # noqa: E402
from fedora_theme_studio.api import (  # noqa: E402
    format_downloads,
    format_size,
    item_downloads,
    item_previews,
    OcsClient,
    _validate_payload,
)
from fedora_theme_studio.config import AppConfig, AppPaths, detect_kind, sanitize_name  # noqa: E402
from fedora_theme_studio.installer import (  # noqa: E402
    InstalledEntry,
    InstallError,
    Manifest,
    install_archive,
    uninstall_entry,
)


def make_tar_xz(path: Path, files: dict[str, bytes]) -> Path:
    with tarfile.open(path, "w:xz") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o644
            tar.addfile(info, io.BytesIO(data))
    return path


def make_zip(path: Path, files: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return path


class PathsMixin(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.paths = AppPaths(data_dir=base / "share", config_dir=base / "config", cache_dir=base / "cache")
        self.manifest = Manifest(self.paths.manifest_file)
        self.item = {"id": 4242, "name": "Mon Thème", "typeid": 135, "xdg_type": "gtk3_themes"}


class InstallerTests(PathsMixin):
    def test_gtk_archive(self) -> None:
        archive = make_tar_xz(
            Path(self.tmp.name) / "theme.tar.xz",
            {
                "Mon-Theme/index.theme": b"[Desktop Entry]\nName=Mon-Theme\n",
                "Mon-Theme/gtk-4.0/gtk.css": b"/* css */",
                "Mon-Theme/gtk-3.0/gtk.css": b"/* css */",
            },
        )
        entry = install_archive(archive, self.item, paths=self.paths, manifest=self.manifest)
        self.assertEqual(entry.kind, "gtk")
        self.assertTrue((self.paths.themes_dir / "Mon-Theme" / "gtk-4.0" / "gtk.css").is_file())
        self.assertEqual(entry.file_count, 3)
        self.assertTrue(self.manifest.is_installed(4242))
        # Rechargement depuis le disque
        reloaded = Manifest(self.paths.manifest_file)
        self.assertEqual(reloaded.get(4242).name, "Mon Thème")
        uninstall_entry(4242, paths=self.paths, manifest=self.manifest)
        self.assertFalse((self.paths.themes_dir / "Mon-Theme").exists())
        self.assertFalse(self.manifest.is_installed(4242))

    def test_shell_theme(self) -> None:
        item = {"id": 10, "name": "Shell X", "typeid": 134, "xdg_type": "gnome_shell_themes"}
        archive = make_zip(
            Path(self.tmp.name) / "shell.zip",
            {"Shell-X/gnome-shell/gnome-shell.css": b"body {}"},
        )
        entry = install_archive(archive, item, paths=self.paths, manifest=self.manifest)
        self.assertEqual(entry.kind, "shell")
        self.assertTrue((self.paths.themes_dir / "Shell-X" / "gnome-shell" / "gnome-shell.css").is_file())

    def test_icons_and_cursors(self) -> None:
        icons = make_tar_xz(
            Path(self.tmp.name) / "icons.tar.xz",
            {
                "Candy/index.theme": b"[Icon Theme]\nName=Candy\n",
                "Candy/apps/foo.svg": b"<svg/>",
            },
        )
        entry = install_archive(
            icons,
            {"id": 11, "name": "Candy", "typeid": 132, "xdg_type": "icons"},
            paths=self.paths,
            manifest=self.manifest,
        )
        self.assertEqual(entry.kind, "icons")
        self.assertTrue((self.paths.icons_dir / "Candy" / "index.theme").is_file())

        cursors = make_tar_xz(
            Path(self.tmp.name) / "cursors.tar.xz",
            {"White/cursor.theme": b"[Icon Theme]\nName=White\n", "White/cursors/left_ptr": b"x"},
        )
        entry = install_archive(
            cursors,
            {"id": 12, "name": "White cursors", "typeid": 107, "xdg_type": "cursors"},
            paths=self.paths,
            manifest=self.manifest,
        )
        self.assertEqual(entry.kind, "cursors")
        self.assertTrue((self.paths.icons_dir / "White" / "cursors" / "left_ptr").is_file())

    def test_wallpapers(self) -> None:
        archive = make_zip(
            Path(self.tmp.name) / "wall.zip",
            {
                "wall/1.jpg": b"jpg",
                "wall/sub/2.png": b"png",
                "wall/readme.txt": b"ignore",
            },
        )
        entry = install_archive(
            archive,
            {"id": 13, "name": "Big Sur", "typeid": 300, "xdg_type": "wallpapers"},
            paths=self.paths,
            manifest=self.manifest,
        )
        self.assertEqual(entry.kind, "wallpapers")
        target = self.paths.backgrounds_dir / "Big Sur"
        self.assertTrue((target / "1.jpg").is_file())
        self.assertTrue((target / "sub" / "2.png").is_file())
        self.assertFalse((target / "readme.txt").exists())
        self.assertEqual(entry.file_count, 2)

    def test_extension(self) -> None:
        meta = json.dumps({"uuid": "dock@example.com", "name": "Dock"}).encode()
        archive = make_zip(
            Path(self.tmp.name) / "ext.zip",
            {
                "dock@example.com/metadata.json": meta,
                "dock@example.com/extension.js": b"// js",
            },
        )
        entry = install_archive(
            archive,
            {"id": 14, "name": "Dock", "typeid": 156, "xdg_type": "gnome_shell_extensions"},
            paths=self.paths,
            manifest=self.manifest,
        )
        self.assertEqual(entry.kind, "extensions")
        self.assertTrue((self.paths.extensions_dir / "dock@example.com" / "extension.js").is_file())

    def test_invalid_extension(self) -> None:
        archive = make_zip(Path(self.tmp.name) / "bad.zip", {"bad/readme.txt": b"x"})
        with self.assertRaises(InstallError):
            install_archive(
                archive,
                {"id": 15, "name": "Bad", "typeid": 156},
                paths=self.paths,
                manifest=self.manifest,
            )

    def test_zip_relative_symlink_accepted(self) -> None:
        archive = Path(self.tmp.name) / "link.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("Theme/index.theme", "Name=Theme\n")
            zf.writestr("Theme/gtk-4.0/gtk.css", "/* css */")
            info = zipfile.ZipInfo("Theme/share/link.xml")
            info.external_attr = (0o120777 << 16)
            zf.writestr(info, "../gtk-4.0/gtk.css")
        entry = install_archive(archive, self.item, paths=self.paths, manifest=self.manifest)
        self.assertEqual(entry.kind, "gtk")
        self.assertTrue((self.paths.themes_dir / "Theme" / "share" / "link.xml").is_file())

    def test_zip_absolute_symlink_refused(self) -> None:
        archive = Path(self.tmp.name) / "abslink.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("Theme/index.theme", "Name=Theme\n")
            info = zipfile.ZipInfo("Theme/link")
            info.external_attr = (0o120777 << 16)
            zf.writestr(info, "/etc/passwd")
        with self.assertRaises(InstallError):
            install_archive(archive, self.item, paths=self.paths, manifest=self.manifest)

    def test_shell_theme_with_index_theme_not_gtk(self) -> None:
        from fedora_theme_studio.scanner import scan_installed

        theme = self.paths.themes_dir / "WhiteSur-Shell"
        (theme / "gnome-shell").mkdir(parents=True)
        (theme / "gnome-shell" / "gnome-shell.css").write_text("/* shell */")
        (theme / "index.theme").write_text("[Desktop Entry]\nName=WhiteSur\n[X-GNOME-Metatheme]\nGtkTheme=WhiteSur-Dark\n")
        items = scan_installed(self.paths, self.manifest)
        gtk_names = [it.name for it in items if it.kind == "gtk"]
        shell_names = [it.name for it in items if it.kind == "shell"]
        self.assertNotIn("WhiteSur", gtk_names)
        self.assertIn("WhiteSur", shell_names)

    def test_zip_traversal_refused(self) -> None:
        archive = make_zip(Path(self.tmp.name) / "evil.zip", {"../../evil.txt": b"x"})
        with self.assertRaises(InstallError):
            install_archive(archive, self.item, paths=self.paths, manifest=self.manifest)

    def test_uninstall_refuses_outside_path(self) -> None:
        entry = installer.InstalledEntry(
            id=99,
            name="evil",
            kind="gtk",
            paths=[str(Path(self.tmp.name) / "outside")],
        )
        (Path(self.tmp.name) / "outside").mkdir()
        self.manifest.add(entry)
        with self.assertRaises(InstallError):
            uninstall_entry(99, paths=self.paths, manifest=self.manifest)
        self.assertTrue((Path(self.tmp.name) / "outside").exists())

    def test_replace_existing_install(self) -> None:
        archive1 = make_tar_xz(
            Path(self.tmp.name) / "v1.tar.xz",
            {"Theme/index.theme": b"Name=Theme\n", "Theme/gtk-4.0/gtk.css": b"v1"},
        )
        archive2 = make_tar_xz(
            Path(self.tmp.name) / "v2.tar.xz",
            {"Theme/index.theme": b"Name=Theme\n", "Theme/gtk-4.0/gtk.css": b"v2"},
        )
        install_archive(archive1, self.item, paths=self.paths, manifest=self.manifest)
        install_archive(archive2, self.item, paths=self.paths, manifest=self.manifest)
        css = (self.paths.themes_dir / "Theme" / "gtk-4.0" / "gtk.css").read_text()
        self.assertEqual(css, "v2")
        self.assertEqual(len(self.manifest.all()), 1)

    def test_progress_monotonic(self) -> None:
        archive = make_zip(
            Path(self.tmp.name) / "w.zip",
            {f"w/{i}.jpg": b"data" for i in range(6)},
        )
        events: list[float] = []
        install_archive(
            archive,
            {"id": 16, "name": "Walls", "typeid": 300},
            paths=self.paths,
            manifest=self.manifest,
            progress=lambda f, m: events.append(f),
        )
        self.assertTrue(events)
        self.assertEqual(events[-1], 1.0)
        self.assertEqual(events, sorted(events))


class ApiHelperTests(unittest.TestCase):
    def test_item_downloads_and_previews(self) -> None:
        item = {
            "id": 1,
            "downloadlink1": "https://a/1.zip",
            "downloadname1": "1.zip",
            "downloadsize1": "2048",
            "downloadmd5sum1": "ABC",
            "downloadlink2": "https://a/2.zip",
            "downloadname2": "2.zip",
            "downloadprice2": "5",
            "previewpic1": "https://img/1.png",
            "previewpic2": "https://img/2.png",
            "previewpic3": "https://img/1.png",
        }
        downloads = item_downloads(item)
        self.assertEqual(len(downloads), 2)
        self.assertEqual(downloads[0]["md5"], "abc")
        self.assertEqual(downloads[1]["price"], "5")
        self.assertEqual(item_previews(item), ["https://img/1.png", "https://img/2.png"])
        self.assertEqual(format_downloads(1225883), "1.2 M")
        self.assertEqual(format_size(334), "334 Ko")
        self.assertEqual(format_size(2048), "2.0 Mo")

    def test_client_parsing(self) -> None:
        client = OcsClient()
        client._get_json = lambda path, params=None, retries=2: {  # type: ignore[method-assign]
            "status": "ok",
            "statuscode": 100,
            "totalitems": "57",
            "data": [{"id": 1}, {"id": 2}],
        }
        items, total = client.list_content((107,), search="white", sortmode="down", page=0, pagesize=24)
        self.assertEqual(total, 57)
        self.assertEqual(len(items), 2)

        client._get_json = lambda path, params=None, retries=2: {  # type: ignore[method-assign]
            "status": "failed",
            "statuscode": 200,
            "message": "rate limit",
        }
        with self.assertRaises(Exception) as ctx:
            _validate_payload(client._get_json("content/data"))
        self.assertIn("Trop de requêtes", str(ctx.exception))


class UpdaterTests(unittest.TestCase):
    def test_versions(self) -> None:
        self.assertTrue(updater.is_newer("1.2.0", "1.1.9"))
        self.assertTrue(updater.is_newer("v2.0.0", "1.9.9"))
        self.assertFalse(updater.is_newer("1.0.0", "1.0.0"))
        self.assertFalse(updater.is_newer("0.9.0", "1.0.0"))
        self.assertEqual(updater.parse_version("v1.4.2"), (1, 4, 2))

    def test_check_for_update(self) -> None:
        releases = {
            "tag_name": "v9.0.0",
            "name": "9.0.0",
            "body": "Notes",
            "html_url": "https://github.com/x/y/releases/tag/v9.0.0",
            "assets": [
                {"name": "Source code (zip)", "browser_download_url": "https://github.com/x/y/archive.zip"},
                {"name": "fedora-theme-studio-9.0.0.zip", "browser_download_url": "https://dl/app.zip", "size": 1234},
            ],
        }
        original = updater.fetch_latest_release
        updater.fetch_latest_release = lambda repo=updater.GITHUB_REPO, timeout=20.0: releases  # type: ignore[assignment]
        try:
            info = updater.check_for_update(current="1.0.0")
            self.assertIsNotNone(info)
            self.assertEqual(info.version, "9.0.0")
            self.assertEqual(info.asset_url, "https://dl/app.zip")
            self.assertIsNone(updater.check_for_update(current="9.0.0"))
            releases["assets"] = []
            fallback = updater.check_for_update(current="1.0.0")
            self.assertIsNotNone(fallback)
            self.assertIsNone(updater.check_for_update(current="9.0.0"))
            if fallback is not None:
                self.assertIn("archive/refs/tags/v9.0.0.zip", fallback.asset_url)
        finally:
            updater.fetch_latest_release = original  # type: ignore[assignment]

    def test_check_for_update_fallback_main_branch(self) -> None:
        original_fetch = updater.fetch_latest_release
        original_main = updater._fetch_main_version
        original_tags = updater._fallback_update

        def no_release(repo=updater.GITHUB_REPO, timeout=20.0):
            raise updater.UpdateError("Aucune release GitHub n'est publiée pour le moment.")

        updater.fetch_latest_release = no_release  # type: ignore[assignment]
        updater._fetch_main_version = lambda repo=updater.GITHUB_REPO, timeout=15.0, branch="main": "0.1.1"  # type: ignore[assignment]
        # Hors ligne : la liste réelle des étiquettes du dépôt ne doit pas influencer le test.
        offline = urllib.error.URLError("hors ligne")
        try:
            with mock.patch("urllib.request.urlopen", side_effect=offline):
                info = updater.check_for_update(current="0.1.0")
                self.assertIsNotNone(info)
                assert info is not None
                self.assertEqual(info.version, "0.1.1")
                self.assertEqual(info.tag, "main")
                self.assertIn("archive/refs/heads/main.zip", info.asset_url)
                self.assertIsNone(updater.check_for_update(current="0.1.1"))
                self.assertIsNone(updater.check_for_update(current="1.0.0"))
        finally:
            updater.fetch_latest_release = original_fetch  # type: ignore[assignment]
            updater._fetch_main_version = original_main  # type: ignore[assignment]
        self.assertIs(updater._fallback_update, original_tags)

    def test_apply_update_swaps_app(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            install_root = base / "app"
            (install_root / "src" / "fedora_theme_studio").mkdir(parents=True)
            (install_root / "bin").mkdir()
            (install_root / "src" / "fedora_theme_studio" / "__init__.py").write_text("old")
            (install_root / "src" / "fedora_theme_studio" / "__main__.py").write_text("old")
            (install_root / "bin" / "fedora-theme-studio").write_text("#!/bin/sh\n")
            archive = make_zip(
                base / "update.zip",
                {
                    "src/fedora_theme_studio/__init__.py": b'__version__ = "9.9.9"\n',
                    "src/fedora_theme_studio/__main__.py": b"print('ok')\n",
                    "bin/fedora-theme-studio": b"#!/bin/sh\npython3 -m fedora_theme_studio\n",
                    "CHANGELOG.md": b"# Changelog\n",
                },
            )
            updater.apply_update(archive, install_root)
            self.assertIn("9.9.9", (install_root / "src" / "fedora_theme_studio" / "__init__.py").read_text())
            self.assertTrue((install_root / "CHANGELOG.md").is_file())
            self.assertFalse(install_root.with_name("app.old").exists())

    def test_apply_update_rejects_incomplete(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            archive = make_zip(base / "bad.zip", {"README.md": b"not the app"})
            with self.assertRaises(updater.UpdateError):
                updater.apply_update(archive, base / "app")

    def test_ego_client_normalize(self) -> None:
        from fedora_theme_studio.api import EgoClient

        client = EgoClient()
        client._shell_version = "49"
        sample = {
            "uuid": "demo@example.com",
            "name": "Demo",
            "pk": 42,
            "description": "Une extension de démonstration",
            "creator": "alice",
            "downloads": 1234,
            "link": "/extension/42/demo/",
            "screenshot": "/extension-data/screenshots/screenshot_42.png",
            "shell_version_map": {"48": {"pk": 1, "version": 1}, "49": {"pk": 2, "version": 3}},
        }
        client._get_json = lambda path, params=None: {  # type: ignore[method-assign]
            "total": 1,
            "numpages": 1,
            "extensions": [sample],
        }
        items, total = client.list_content(search="demo", sortmode="alpha", page=0, pagesize=24)
        self.assertEqual(total, 1)
        self.assertEqual(len(items), 1)
        item = items[0]
        self.assertEqual(item["id"], -42)
        self.assertEqual(item["name"], "Demo")
        self.assertEqual(item["_source"], "ego")
        self.assertEqual(item["_uuid"], "demo@example.com")
        self.assertEqual(item["version"], "3")
        self.assertTrue(item["previewpic1"].endswith("screenshot_42.png"))
        self.assertNotIn("downloadlink1", item)

        def fake_content(path, params=None):
            self.assertEqual(params.get("shell_version"), "49")
            return {**sample, "download_url": "/download-extension/demo@example.com.shell-extension.zip?version_tag=2"}

        client._get_json = fake_content  # type: ignore[method-assign]
        full = client.content("demo@example.com")
        self.assertIn("download-extension/demo@example.com", full["downloadlink1"])
        self.assertEqual(full["downloadprice1"], "0")
        from fedora_theme_studio.api import item_id

        self.assertEqual(item_id(full), -42)

    def test_install_archive_uses_given_download(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            paths = AppPaths(data_dir=base / "share", config_dir=base / "config", cache_dir=base / "cache")
            manifest = Manifest(paths.manifest_file)
            item = {
                "id": 500,
                "name": "Pack",
                "typeid": 132,
                "xdg_type": "icons",
                "downloadlink1": "https://a/one.tar.xz",
                "downloadname1": "one.tar.xz",
                "downloadlink2": "https://a/two.tar.xz",
                "downloadname2": "two.tar.xz",
            }
            archive = make_zip(base / "two.zip", {"Two/index.theme": b"[Icon Theme]\nName=Two\n", "Two/apps/a.svg": b"<svg/>"})
            chosen = {"url": "https://a/two.tar.xz", "name": "two.tar.xz", "price": "0", "version": "2", "size_kb": 10, "md5": ""}
            entry = install_archive(archive, item, paths=paths, manifest=manifest, download=chosen)
            self.assertEqual(entry.download_name, "two.tar.xz")
            self.assertEqual(entry.version, "2")
            self.assertTrue((paths.icons_dir / "Two" / "index.theme").is_file())

    def test_install_extension_zip_root_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            paths = AppPaths(data_dir=base / "share", config_dir=base / "config", cache_dir=base / "cache")
            manifest = Manifest(paths.manifest_file)
            meta = json.dumps({"uuid": "ego@example.com", "name": "EGO"}).encode()
            archive = make_zip(
                base / "ego.zip",
                {
                    "metadata.json": meta,
                    "extension.js": b"// js",
                    "schemas/org.gnome.shell.extensions.ego.gschema.xml": b"<schemalist/>",
                },
            )
            entry = install_archive(
                archive,
                {"id": -77, "name": "EGO", "typeid": 156, "xdg_type": "gnome_shell_extensions"},
                paths=paths,
                manifest=manifest,
            )
            self.assertEqual(entry.kind, "extensions")
            self.assertEqual(entry.id, -77)
            self.assertTrue((paths.extensions_dir / "ego@example.com" / "metadata.json").is_file())
            self.assertTrue((paths.extensions_dir / "ego@example.com" / "extension.js").is_file())

    def test_presets_roundtrip_json_and_zip(self) -> None:
        import zipfile

        from fedora_theme_studio import presets, system_config
        from fedora_theme_studio.config import AppConfig
        from fedora_theme_studio.scanner import scan_installed

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            paths = AppPaths(data_dir=base / "data1", config_dir=base / "config1", cache_dir=base / "cache1")
            theme = paths.themes_dir / "WhiteSur-Dark"
            (theme / "gtk-3.0").mkdir(parents=True)
            (theme / "gtk-3.0" / "gtk.css").write_text("/* css */", encoding="utf-8")
            wallpaper = paths.backgrounds_dir / "beach.jpg"
            wallpaper.parent.mkdir(parents=True, exist_ok=True)
            wallpaper.write_bytes(b"jpgdata")
            ext = paths.extensions_dir / "dock@example.com"
            ext.mkdir(parents=True, exist_ok=True)
            (ext / "metadata.json").write_text('{"uuid": "dock@example.com", "name": "Dock"}', encoding="utf-8")
            manifest = Manifest(paths.manifest_file)
            manifest.add(
                InstalledEntry(
                    id=123,
                    name="WhiteSur-Dark",
                    kind="gtk",
                    paths=[str(theme)],
                    file_count=1,
                )
            )
            config = AppConfig(detail_view="popup", titlebar_minimize=False, titlebar_buttons_left=True)

            calls: list[tuple[str, object]] = []
            current = system_config.CurrentSettings(
                gtk="WhiteSur-Dark",
                shell="",
                icons="Papirus",
                cursors="WhiteSur-cursors",
                wallpaper=wallpaper.resolve().as_uri(),
                fonts={"interface": "Cantarell 12", "monospace": "Mono 10"},
                enabled_extensions={"dock@example.com"},
            )
            originals = {
                "read_current": system_config.read_current,
                "apply_setting": system_config.apply_setting,
                "apply_fonts": system_config.apply_fonts,
                "apply_wallpaper": system_config.apply_wallpaper,
                "set_extension_enabled": system_config.set_extension_enabled,
            }
            system_config.read_current = lambda runner=None: current  # type: ignore[assignment]
            system_config.apply_setting = lambda kind, value, runner=None: (  # type: ignore[assignment]
                calls.append((kind, value)) or system_config.CommandResult(True, f"{kind} ok")
            )
            system_config.apply_fonts = lambda fonts, runner=None: (  # type: ignore[assignment]
                calls.append(("fonts", dict(fonts))) or system_config.CommandResult(True, "polices ok")
            )
            system_config.apply_wallpaper = lambda value, runner=None, options=None: (  # type: ignore[assignment]
                calls.append(("wallpapers", value)) or system_config.CommandResult(True, "fond ok")
            )
            system_config.set_extension_enabled = lambda uuid, enabled, runner=None: (  # type: ignore[assignment]
                calls.append(("extension", (uuid, enabled))) or system_config.CommandResult(True, "ext ok")
            )
            try:
                preset = presets.save_named_preset(paths, manifest, config, "Mon Bureau")
                self.assertTrue(Path(preset["_path"]).is_file())
                self.assertEqual(preset["settings"]["gtk"], "WhiteSur-Dark")
                self.assertTrue(preset["settings"]["wallpaper"].startswith("data:"))
                self.assertEqual(preset["app"]["detail_view"], "popup")
                saved = presets.list_presets(paths)
                self.assertEqual(len(saved), 1)
                self.assertIn("WhiteSur-Dark", presets.preset_summary(saved[0]))

                # Export JSON et relecture
                json_file = presets.write_preset_file(preset, base / "export" / "mon-preset")
                self.assertEqual(json_file.suffix, ".json")
                loaded = presets.load_preset_file(json_file)
                self.assertEqual(loaded["name"], "Mon Bureau")
                with self.assertRaises(presets.PresetError):
                    presets.validate_preset({"format": "autre"})
                bad_file = base / "bad.json"
                bad_file.write_text("{\"hello\": 1}", encoding="utf-8")
                with self.assertRaises(presets.PresetError):
                    presets.load_preset_file(bad_file)

                # Archive ZIP complète
                items = scan_installed(paths, manifest)
                archive = presets.export_backup_zip(preset, items, paths, base / "backup.zip")
                self.assertTrue(archive.is_file())
                with zipfile.ZipFile(archive) as zf:
                    names = zf.namelist()
                self.assertIn("preset.json", names)
                self.assertIn("files/gtk/WhiteSur-Dark/gtk-3.0/gtk.css", names)
                self.assertIn("files/wallpapers/beach.jpg", names)
                self.assertIn("files/extensions/dock@example.com/metadata.json", names)

                # Restauration dans un autre dossier
                paths2 = AppPaths(data_dir=base / "data2", config_dir=base / "config2", cache_dir=base / "cache2")
                manifest2 = Manifest(paths2.manifest_file)
                config2 = AppConfig()
                calls.clear()
                restored, copied = presets.import_backup_zip(archive, paths2, config2, manifest2)
                self.assertEqual(restored["name"], "Mon Bureau")
                self.assertGreaterEqual(copied, 3)
                self.assertTrue((paths2.themes_dir / "WhiteSur-Dark" / "gtk-3.0" / "gtk.css").is_file())
                self.assertTrue((paths2.backgrounds_dir / "beach.jpg").is_file())
                self.assertTrue((paths2.extensions_dir / "dock@example.com" / "metadata.json").is_file())
                self.assertEqual(config2.detail_view, "popup")
                self.assertFalse(config2.titlebar_minimize)
                self.assertTrue(config2.titlebar_buttons_left)
                self.assertTrue(manifest2.all())
                kinds = {entry.kind for entry in manifest2.all()}
                self.assertIn("gtk", kinds)
                self.assertIn(("gtk", "WhiteSur-Dark"), calls)
                self.assertIn(("icons", "Papirus"), calls)
                self.assertIn(("cursors", "WhiteSur-cursors"), calls)
                self.assertIn(("fonts", {"interface": "Cantarell 12", "monospace": "Mono 10"}), calls)
                self.assertIn(("extension", ("dock@example.com", True)), calls)
                wallpaper_calls = [value for kind, value in calls if kind == "wallpapers"]
                self.assertTrue(wallpaper_calls and wallpaper_calls[0].endswith("backgrounds/beach.jpg"))
                scanned = scan_installed(paths2, manifest2)
                self.assertTrue(any(it.kind == "gtk" and it.name == "WhiteSur-Dark" for it in scanned))

                presets.delete_preset_file(preset["_path"])
                self.assertEqual(presets.list_presets(paths), [])
            finally:
                for name, original in originals.items():
                    setattr(system_config, name, original)

    def test_wallpaper_options_and_sources(self) -> None:
        from fedora_theme_studio import scanner, system_config

        commands: list[list[str]] = []

        class Result:
            returncode = 0
            stdout = ""
            stderr = ""

        def runner(cmd, **_kwargs):
            commands.append(list(cmd))
            return Result()

        result = system_config.apply_wallpaper("/home/ps5/beach.jpg", runner, options="scaled")
        self.assertTrue(result.ok)
        self.assertTrue(any("picture-options" in " ".join(c) and "scaled" in " ".join(c) for c in commands))
        self.assertTrue(any("picture-uri-dark" in " ".join(c) for c in commands))
        commands.clear()
        result = system_config.apply_setting("wallpapers", "/home/ps5/beach.jpg", runner, "stretched")
        self.assertTrue(result.ok)
        self.assertTrue(any("picture-options" in " ".join(c) and "stretched" in " ".join(c) for c in commands))
        commands.clear()
        system_config.apply_wallpaper("/home/ps5/beach.jpg", runner)
        self.assertFalse(any("picture-options" in " ".join(c) for c in commands))
        self.assertEqual([key for key, _label in system_config.WALLPAPER_OPTIONS][:2], ["zoom", "scaled"])

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            paths = AppPaths(data_dir=base / "data", config_dir=base / "config", cache_dir=base / "cache")
            local_img = paths.backgrounds_dir / "local.jpg"
            local_img.parent.mkdir(parents=True, exist_ok=True)
            local_img.write_bytes(b"jpg")
            pictures = base / "Images"
            pictures.mkdir()
            (pictures / "photo.png").write_bytes(b"png")
            (pictures / "notes.txt").write_text("x", encoding="utf-8")
            system = base / "sysbg"
            (system / "wallpapers").mkdir(parents=True)
            (system / "wallpapers" / "fedora.png").write_bytes(b"png")
            originals = (scanner.user_pictures_dir, scanner.system_wallpaper_dirs)
            scanner.user_pictures_dir = lambda: pictures  # type: ignore[assignment]
            scanner.system_wallpaper_dirs = lambda: [system / "wallpapers"]  # type: ignore[assignment]
            try:
                sources = scanner.scan_wallpapers(paths)
            finally:
                scanner.user_pictures_dir, scanner.system_wallpaper_dirs = originals
            self.assertEqual(sorted(sources.keys()), ["local", "pictures", "system"])
            self.assertEqual([it.name for it in sources["local"]], ["local.jpg"])
            self.assertEqual([it.name for it in sources["pictures"]], ["photo.png"])
            self.assertEqual([it.name for it in sources["system"]], ["fedora.png"])
            self.assertEqual(sources["pictures"][0].kind, "wallpapers")

    def test_language_config_and_translation(self) -> None:
        from fedora_theme_studio import i18n

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            paths = AppPaths(data_dir=base / "data", config_dir=base / "config", cache_dir=base / "cache")
            config = AppConfig(language="en")
            config.save(paths)
            loaded = AppConfig.load(paths)
            self.assertEqual(loaded.language, "en")
            config_bad = AppConfig()
            self.assertEqual(config_bad.language, "fr")
            i18n.set_language("en")
            self.assertEqual(i18n.tr("Parcourir"), "Browse")
            self.assertEqual(i18n.tr("Installés"), "Installed")
            i18n.set_language("fr")
            self.assertEqual(i18n.tr("Parcourir"), "Parcourir")
            self.assertEqual(len(i18n.LANGUAGES), 2)

    def test_asset_contains_minimal_files(self) -> None:
        """L'archive de release ne doit contenir que le code nécessaire."""
        workflow = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
        self.assertIn("src/fedora_theme_studio", workflow)
        self.assertIn("bin/fedora-theme-studio", workflow)
        self.assertNotIn("docs/", workflow)
        self.assertNotIn("tests", workflow)


class DependenciesTests(unittest.TestCase):
    def test_missing_packages_with_runner(self) -> None:
        from fedora_theme_studio import dependencies

        class Result:
            def __init__(self, code: int):
                self.returncode = code

        codes = {"gtk4": 1, "vte291-gtk4": 1}

        def runner(cmd, **kwargs):
            code = cmd[2]
            if "Vte" in code:
                return Result(codes["vte291-gtk4"])
            if "Gtk" in code:
                return Result(codes["gtk4"])
            return Result(0)

        self.assertEqual(dependencies.missing_packages(runner), ["gtk4", "vte291-gtk4"])
        self.assertEqual(dependencies.missing_packages(runner, only_required=True), ["gtk4"])
        codes["gtk4"] = 0
        self.assertEqual(dependencies.missing_packages(runner), ["vte291-gtk4"])
        self.assertEqual(dependencies.missing_packages(runner, only_required=True), [])

    def test_install_command(self) -> None:
        from fedora_theme_studio import dependencies

        self.assertEqual(
            dependencies.install_command(dependencies.FEDORA_PACKAGES, prefix=["pkexec"]),
            ["pkexec", "dnf", "install", "-y", "python3-gobject", "gtk4", "libadwaita", "vte291-gtk4"],
        )
        self.assertIn("dnf", dependencies.install_command(["gtk4"])[0:])
        self.assertTrue(dependencies.install_packages([]))

    def test_fedora_packages_complete(self) -> None:
        from fedora_theme_studio import dependencies

        self.assertEqual(
            set(dependencies.FEDORA_PACKAGES),
            {"python3-gobject", "gtk4", "libadwaita", "vte291-gtk4"},
        )
        self.assertIn("sudo dnf install -y python3-gobject gtk4 libadwaita vte291-gtk4", dependencies.manual_help())

    def test_icon_and_screenshots_exist(self) -> None:
        self.assertTrue((ROOT / "data" / "io.github.nexgen999.FedoraThemeStudio.png").is_file())
        self.assertTrue((ROOT / "data" / "io.github.nexgen999.FedoraThemeStudio.svg").is_file())
        for name in ("browse", "detail", "installed", "terminal"):
            shot = ROOT / "docs" / "screenshots" / f"{name}.png"
            self.assertTrue(shot.is_file(), f"capture manquante : {shot}")
            self.assertGreater(shot.stat().st_size, 10_000)
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for name in ("browse", "detail", "installed", "terminal"):
            self.assertIn(f"docs/screenshots/{name}.png", readme)
        self.assertIn("curl -fsSL", readme)



class ScannerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.paths = AppPaths(
            data_dir=self.base / "share",
            config_dir=self.base / "config",
            cache_dir=self.base / "cache",
            legacy_themes_dir=self.base / "legacy_themes",
        )
        self.manifest = Manifest(self.paths.manifest_file)
        # Thème GTK + Shell + aperçu
        theme = self.paths.themes_dir / "WhiteSur-Dark"
        (theme / "gtk-3.0").mkdir(parents=True)
        (theme / "gtk-4.0").mkdir(parents=True)
        (theme / "gnome-shell").mkdir(parents=True)
        (theme / "gnome-shell" / "gnome-shell.css").write_text("/* css */")
        (theme / "thumbnail.png").write_bytes(b"png")
        (theme / "index.theme").write_text("[Desktop Entry]\nName=WhiteSur-Dark\n")
        # Thème legacy dans ~/.themes
        legacy = self.base / "legacy_themes" / "Orchis"
        (legacy / "gtk-3.0").mkdir(parents=True)
        # Icônes
        icons = self.paths.icons_dir / "Papirus"
        (icons / "16x16").mkdir(parents=True)
        (icons / "index.theme").write_text("[Icon Theme]\nName=Papirus\nDirectories=16x16\n")
        # Curseurs
        cursors = self.paths.icons_dir / "WhiteSur-cursors"
        (cursors / "cursors").mkdir(parents=True)
        (cursors / "cursor.theme").write_text("[Icon Theme]\nName=WhiteSur-cursors\n")
        (cursors / "cursors" / "left_ptr").write_bytes(b"x")
        # Fond d'écran
        (self.paths.backgrounds_dir / "BigSur").mkdir(parents=True)
        (self.paths.backgrounds_dir / "BigSur" / "beach.jpg").write_bytes(b"jpg")
        (self.paths.backgrounds_dir / "BigSur" / "readme.txt").write_text("ignore")
        # Extension
        ext = self.paths.extensions_dir / "dock@example.com"
        ext.mkdir(parents=True)
        (ext / "metadata.json").write_text(json.dumps({"uuid": "dock@example.com", "name": "Dock", "description": "Barre"}))
        # Entrée gérée par l'application
        self.manifest.add(
            installer.InstalledEntry(
                id=11,
                name="Papirus",
                kind="icons",
                paths=[str(icons)],
                installed_at="2026-12-22T12:00:00+00:00",
            )
        )

    def test_scan_detects_existing_items(self) -> None:
        from fedora_theme_studio.scanner import scan_installed

        items = scan_installed(self.paths, self.manifest)
        by_kind: dict[str, list] = {}
        for item in items:
            by_kind.setdefault(item.kind, []).append(item)
        self.assertEqual(sorted(it.name for it in by_kind["gtk"]), ["Orchis", "WhiteSur-Dark"])
        self.assertEqual([it.name for it in by_kind["shell"]], ["WhiteSur-Dark"])
        self.assertTrue(by_kind["shell"][0].preview.endswith("thumbnail.png"))
        self.assertEqual([it.name for it in by_kind["icons"]], ["Papirus"])
        self.assertTrue(by_kind["icons"][0].managed)
        self.assertEqual(by_kind["icons"][0].entry_id, 11)
        self.assertEqual([it.name for it in by_kind["cursors"]], ["WhiteSur-cursors"])
        self.assertEqual([it.path.split("/")[-1] for it in by_kind["wallpapers"]], ["beach.jpg"])
        self.assertEqual([it.uuid for it in by_kind["extensions"]], ["dock@example.com"])
        self.assertFalse(by_kind["gtk"][0].managed)

    def test_remove_unmanaged(self) -> None:
        from fedora_theme_studio.scanner import remove_unmanaged

        target = self.paths.themes_dir / "WhiteSur-Dark"
        remove_unmanaged(str(target), self.paths)
        self.assertFalse(target.exists())
        with self.assertRaises(ValueError):
            remove_unmanaged(str(self.base / "share"), self.paths)
        with self.assertRaises(ValueError):
            remove_unmanaged(str(self.paths.themes_dir), self.paths)


class SystemConfigTests(unittest.TestCase):
    class Result:
        def __init__(self, code: int = 0, out: str = "", err: str = ""):
            self.returncode = code
            self.stdout = out
            self.stderr = err

    def _runner(self, responses: dict[str, "SystemConfigTests.Result"] | None = None):
        calls: list[list[str]] = []
        responses = responses or {}

        def runner(cmd, **kwargs):
            calls.append(list(cmd))
            key = " ".join(cmd[:3])
            return responses.get(key, self.Result())

        return runner, calls

    def test_variant_and_color_scheme(self) -> None:
        from fedora_theme_studio import system_config

        self.assertEqual(system_config.variant_string("WhiteSur-Dark"), "'WhiteSur-Dark'")
        self.assertEqual(system_config.variant_string("a'b"), "'a\\'b'")
        self.assertEqual(system_config.color_scheme_for("WhiteSur-Dark"), "prefer-dark")
        self.assertEqual(system_config.color_scheme_for("Adwaita"), "default")
        self.assertEqual(system_config.color_scheme_for("Nordic Night"), "prefer-dark")
        self.assertEqual(
            system_config.gtk_theme_command("Orchis"),
            ["gsettings", "set", "org.gnome.desktop.interface", "gtk-theme", "'Orchis'"],
        )

    def test_read_current(self) -> None:
        from fedora_theme_studio import system_config

        responses = {
            "gsettings get org.gnome.desktop.interface": self.Result(out="'WhiteSur-Dark'\n"),
            "gsettings get org.gnome.shell.extensions.user-theme": self.Result(out="'Flat-Remix'\n"),
            "gnome-extensions list": self.Result(out="dock@example.com\nother@example.com\n"),
        }
        runner, _calls = self._runner(responses)
        # Distinguer les clés par la commande complète
        def runner2(cmd, **kwargs):
            if cmd[:3] == ["gsettings", "get", "org.gnome.desktop.interface"]:
                return {
                    "gtk-theme": self.Result(out="'WhiteSur-Dark'\n"),
                    "icon-theme": self.Result(out="'Papirus'\n"),
                    "cursor-theme": self.Result(out="'WhiteSur-cursors'\n"),
                    "font-name": self.Result(out="'Cantarell 11'\n"),
                    "document-font-name": self.Result(out="'Cantarell 11'\n"),
                    "monospace-font-name": self.Result(out="'Source Code Pro 10'\n"),
                }.get(cmd[3], self.Result(1))
            if cmd[:3] == ["gsettings", "get", "org.gnome.desktop.wm.preferences"]:
                return self.Result(out="'Cantarell Bold 11'\n")
            if cmd[:3] == ["gsettings", "get", "org.gnome.shell.extensions.user-theme"]:
                return self.Result(out="'Flat-Remix'\n")
            if cmd[:3] == ["gsettings", "get", "org.gnome.desktop.background"]:
                return self.Result(out="'file:///home/ps5/beach.jpg'\n")
            if cmd[:2] == ["gnome-extensions", "list"]:
                return self.Result(out="dock@example.com\n" + system_config.USER_THEME_EXTENSION + "\n")
            return self.Result(1, err="missing")
        current = system_config.read_current(runner2)
        self.assertEqual(current.gtk, "WhiteSur-Dark")
        self.assertEqual(current.shell, "Flat-Remix")
        self.assertEqual(current.icons, "Papirus")
        self.assertEqual(current.cursors, "WhiteSur-cursors")
        self.assertEqual(current.wallpaper, "file:///home/ps5/beach.jpg")
        self.assertIn("dock@example.com", current.enabled_extensions)
        self.assertIn(system_config.USER_THEME_EXTENSION, current.enabled_extensions)
        self.assertEqual(system_config.preview_uri("file:///home/ps5/beach.jpg"), "/home/ps5/beach.jpg")
        self.assertEqual(current.fonts["interface"], "Cantarell 11")
        self.assertEqual(current.fonts["monospace"], "Source Code Pro 10")
        self.assertEqual(current.fonts["titlebar"], "Cantarell Bold 11")

    def test_apply_commands(self) -> None:
        from fedora_theme_studio import system_config

        runner, calls = self._runner()
        self.assertTrue(system_config.apply_gtk_theme("WhiteSur-Dark", runner).ok)
        self.assertEqual(calls[0], ["gsettings", "set", "org.gnome.desktop.interface", "gtk-theme", "'WhiteSur-Dark'"])
        self.assertEqual(calls[1], ["gsettings", "set", "org.gnome.desktop.interface", "color-scheme", "'prefer-dark'"])

        calls.clear()
        self.assertTrue(system_config.apply_icon_theme("Papirus", runner).ok)
        self.assertEqual(calls[0][-2:], ["icon-theme", "'Papirus'"])

        calls.clear()
        self.assertTrue(system_config.apply_cursor_theme("WhiteSur-cursors", runner).ok)
        self.assertEqual(calls[0][-2:], ["cursor-theme", "'WhiteSur-cursors'"])

        calls.clear()
        self.assertTrue(system_config.apply_shell_theme("Flat-Remix", runner).ok)
        self.assertEqual(calls[0], ["gnome-extensions", "enable", system_config.USER_THEME_EXTENSION])
        self.assertEqual(calls[1][-2:], ["name", "'Flat-Remix'"])

        calls.clear()
        self.assertTrue(system_config.apply_wallpaper("/home/ps5/beach.jpg", runner).ok)
        self.assertEqual(calls[0][-2:], ["picture-uri", "'file:///home/ps5/beach.jpg'"])
        self.assertEqual(calls[1][-2:], ["picture-uri-dark", "'file:///home/ps5/beach.jpg'"])

        calls.clear()
        self.assertTrue(system_config.set_extension_enabled("dock@example.com", True, runner).ok)
        self.assertEqual(calls[0], ["gnome-extensions", "enable", "dock@example.com"])

    def test_default_shell_disables_user_themes(self) -> None:
        from fedora_theme_studio import system_config

        runner, calls = self._runner()
        result = system_config.apply_shell_theme("", runner)
        self.assertTrue(result.ok)
        self.assertEqual(calls[0], ["gnome-extensions", "disable", system_config.USER_THEME_EXTENSION])

        def no_user_theme(cmd, **kwargs):
            if cmd[:2] == ["gnome-extensions", "list"]:
                return self.Result(out="dock@example.com\n")
            if cmd[1:4] == ["get", system_config.SCHEMA_USER_THEME, "name"]:
                return self.Result(out="'WhiteSur-Dark'\n")
            if cmd[:3] == ["gsettings", "get", "org.gnome.desktop.interface"]:
                return self.Result(out="'Adwaita'\n")
            return self.Result(0, out="''")
        current = system_config.read_current(no_user_theme)
        self.assertEqual(current.shell, "")

    def test_default_items_include_adwaita(self) -> None:
        from fedora_theme_studio.scanner import default_items

        defaults = default_items()
        gtk_values = [it.value for it in defaults["gtk"]]
        self.assertIn("Adwaita", gtk_values)
        self.assertIn("", [it.value for it in defaults["shell"]])
        self.assertIn("Adwaita", [it.value for it in defaults["icons"]])
        self.assertIn("Adwaita", [it.value for it in defaults["cursors"]])

    def test_apply_failure_reported(self) -> None:
        from fedora_theme_studio import system_config

        def failing(cmd, **kwargs):
            return self.Result(1, err="No such schema org.gnome.shell.extensions.user-theme")

        result = system_config.apply_shell_theme("Flat-Remix", failing)
        self.assertFalse(result.ok)
        self.assertIn("User Themes", result.message)

    def test_fonts_commands(self) -> None:
        from fedora_theme_studio import system_config

        self.assertEqual(
            system_config.font_command("interface", "Ubuntu 12"),
            ["gsettings", "set", "org.gnome.desktop.interface", "font-name", "'Ubuntu 12'"],
        )
        self.assertEqual(
            system_config.reset_font_command("monospace"),
            ["gsettings", "reset", "org.gnome.desktop.interface", "monospace-font-name"],
        )
        runner, calls = self._runner()
        result = system_config.apply_fonts(
            {"interface": "Ubuntu 12", "document": "Ubuntu 11", "monospace": "Fira Code 10", "titlebar": "Ubuntu Bold 12"},
            runner,
        )
        self.assertTrue(result.ok)
        self.assertEqual(len(calls), 4)
        self.assertEqual(calls[0][-2:], ["font-name", "'Ubuntu 12'"])
        self.assertEqual(calls[3][:3], ["gsettings", "set", "org.gnome.desktop.wm.preferences"])
        calls.clear()
        self.assertTrue(system_config.apply_font("inconnu", "X 10", runner).ok is False)
        self.assertTrue(system_config.reset_fonts(runner).ok)
        self.assertEqual(len(calls), 4)
        self.assertTrue(all(c[:2] == ["gsettings", "reset"] for c in calls))

    def test_apply_setting_dispatch(self) -> None:
        from fedora_theme_studio import system_config

        runner, calls = self._runner()
        self.assertTrue(system_config.apply_setting("gtk", "Orchis", runner).ok)
        self.assertTrue(system_config.apply_setting("icons", "Papirus", runner).ok)
        self.assertTrue(system_config.apply_setting("cursors", "Adwaita", runner).ok)
        self.assertFalse(system_config.apply_setting("inconnu", "x", runner).ok)
        self.assertGreaterEqual(len(calls), 4)


class ConfigTests(unittest.TestCase):
    def test_helpers(self) -> None:
        from fedora_theme_studio.config import CATEGORIES

        self.assertTrue(any(c.source == "ego" and c.key == "ego" for c in CATEGORIES))
        self.assertTrue(any(c.source == "ocs" for c in CATEGORIES))
        self.assertEqual(detect_kind({"typeid": 134}, "gtk"), "shell")
        self.assertEqual(detect_kind({"xdg_type": "cursors"}, "gtk"), "cursors")
        self.assertEqual(detect_kind({"typeid": 566}, "gtk"), "gtk")
        self.assertEqual(sanitize_name("../evil/name"), "_evil_name")
        self.assertEqual(sanitize_name("   ", "x"), "x")
        self.assertEqual(sanitize_name("WhiteSur"), "WhiteSur")

    def test_app_config_new_options(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            paths = AppPaths(data_dir=base / "share", config_dir=base / "config", cache_dir=base / "cache")
            config = AppConfig()
            self.assertEqual(config.detail_view, "page")
            self.assertEqual(config.decoration_layout(), ":minimize,maximize,close")
            config.detail_view = "popup"
            config.titlebar_minimize = False
            config.titlebar_maximize = True
            config.titlebar_buttons_left = True
            config.save(paths)
            self.assertEqual(config.decoration_layout(), "maximize,close:")
            loaded = AppConfig.load(paths)
            self.assertEqual(loaded.detail_view, "popup")
            self.assertFalse(loaded.titlebar_minimize)
            self.assertTrue(loaded.titlebar_buttons_left)
            self.assertEqual(loaded.decoration_layout(), "maximize,close:")
            paths.config_file.write_text('{"detail_view": "invalide"}', encoding="utf-8")
            self.assertEqual(AppConfig.load(paths).detail_view, "page")

    def test_changelog_readable(self) -> None:
        self.assertIn(__version__, updater.read_changelog())

    def test_uninstall_application_cleans_app_keeps_themes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            data = home / ".local" / "share"
            config = home / ".config"
            cache = home / ".cache"
            app_root = data / "fedora-theme-studio" / "app"
            (app_root / "bin").mkdir(parents=True)
            (app_root / "bin" / "fedora-theme-studio").write_text("#!/bin/sh\n", encoding="utf-8")
            launcher = home / ".local" / "bin" / "fedora-theme-studio"
            launcher.parent.mkdir(parents=True)
            launcher.write_text("#!/bin/sh\n", encoding="utf-8")
            desktop = data / "applications" / "io.github.nexgen999.FedoraThemeStudio.desktop"
            desktop.parent.mkdir(parents=True)
            desktop.write_text("[Desktop Entry]\n", encoding="utf-8")
            metainfo = data / "metainfo" / "io.github.nexgen999.FedoraThemeStudio.metainfo.xml"
            metainfo.parent.mkdir(parents=True)
            metainfo.write_text("<component/>", encoding="utf-8")
            icon_svg = data / "icons" / "hicolor" / "scalable" / "apps" / "io.github.nexgen999.FedoraThemeStudio.svg"
            icon_png = data / "icons" / "hicolor" / "512x512" / "apps" / "io.github.nexgen999.FedoraThemeStudio.png"
            for icon in (icon_svg, icon_png):
                icon.parent.mkdir(parents=True, exist_ok=True)
                icon.write_text("x", encoding="utf-8")
            cache_dir = cache / "fedora-theme-studio"
            cache_dir.mkdir(parents=True)
            (cache_dir / "updates").mkdir()
            cfg_dir = config / "fedora-theme-studio"
            cfg_dir.mkdir(parents=True)
            (cfg_dir / "config.json").write_text("{}", encoding="utf-8")
            theme = data / "themes" / "WhiteSur-Dark"
            theme.mkdir(parents=True)
            (theme / "index.theme").write_text("[Desktop Entry]\n", encoding="utf-8")
            wallpaper = data / "backgrounds" / "beach.jpg"
            wallpaper.parent.mkdir(parents=True)
            wallpaper.write_bytes(b"jpg")

            removed = updater.uninstall_application(home=home, defer=False, remove_config=False)
            self.assertTrue(removed)
            for gone in (app_root.parent, launcher, desktop, metainfo, icon_svg, icon_png, cache_dir):
                self.assertFalse(gone.exists(), gone)
            # Conservés : thèmes, fonds d'écran et configuration de l'application
            self.assertTrue((theme / "index.theme").is_file())
            self.assertTrue(wallpaper.is_file())
            self.assertTrue((cfg_dir / "config.json").is_file())

            # Deuxième passage : supprime aussi les réglages et presets
            updater.uninstall_application(home=home, defer=False, remove_config=True)
            self.assertFalse(cfg_dir.exists())
            self.assertTrue(theme.is_dir())


if __name__ == "__main__":
    unittest.main()
