"""Tests du backend (sans GTK) : installation, désinstallation, API, mises à jour."""

from __future__ import annotations

import hashlib
import io
import json
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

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
from fedora_theme_studio.config import AppPaths, detect_kind, sanitize_name  # noqa: E402
from fedora_theme_studio.installer import (  # noqa: E402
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
            with self.assertRaises(updater.UpdateError):
                updater.check_for_update(current="1.0.0")
        finally:
            updater.fetch_latest_release = original  # type: ignore[assignment]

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


class ConfigTests(unittest.TestCase):
    def test_helpers(self) -> None:
        self.assertEqual(detect_kind({"typeid": 134}, "gtk"), "shell")
        self.assertEqual(detect_kind({"xdg_type": "cursors"}, "gtk"), "cursors")
        self.assertEqual(detect_kind({"typeid": 566}, "gtk"), "gtk")
        self.assertEqual(sanitize_name("../evil/name"), "_evil_name")
        self.assertEqual(sanitize_name("   ", "x"), "x")
        self.assertEqual(sanitize_name("WhiteSur"), "WhiteSur")

    def test_changelog_readable(self) -> None:
        self.assertIn(__version__, updater.read_changelog())


if __name__ == "__main__":
    unittest.main()
