"""Tests des nouvelles fonctions : archives, file de téléchargement, rollback, GTK 4, mises à jour, diagnostic."""

from __future__ import annotations

import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fedora_theme_studio import dependencies, diagnostics, downloads, installer, presets, scanner, system_config, updater  # noqa: E402
from fedora_theme_studio.api import EgoClient, OcsClient  # noqa: E402
from fedora_theme_studio.config import AppConfig, AppPaths  # noqa: E402
from fedora_theme_studio.installer import Manifest  # noqa: E402


def make_zip(path: Path, files: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return path


class FeatureTestBase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.paths = AppPaths(
            data_dir=self.base / "share",
            config_dir=self.base / "config",
            cache_dir=self.base / "cache",
            legacy_themes_dir=self.base / "home" / ".themes",
        )
        self.manifest = Manifest(self.paths.manifest_file)
        self.config = AppConfig()


class ArchiveCacheTests(FeatureTestBase):
    def test_install_item_keeps_archive_by_category_and_reuses_it(self) -> None:
        archive_bytes = make_zip(
            self.base / "src.zip",
            {"Candy/index.theme": b"[Icon Theme]\nName=Candy\n", "Candy/apps/a.svg": b"<svg/>"},
        ).read_bytes()
        calls: list[str] = []
        original = installer.download_file

        def fake_download(url, dest, **kwargs):
            calls.append(url)
            Path(dest).parent.mkdir(parents=True, exist_ok=True)
            Path(dest).write_bytes(archive_bytes)
            progress = kwargs.get("progress")
            if progress:
                progress(1.0, "Téléchargement terminé")
            Path(dest).replace(Path(dest))

        installer.download_file = fake_download  # type: ignore[assignment]
        self.addCleanup(setattr, installer, "download_file", original)
        item = {
            "id": 777,
            "name": "Candy",
            "typeid": 132,
            "xdg_type": "icons",
            "downloadlink1": "https://example.test/candy.zip",
            "downloadname1": "candy.zip",
            "downloadprice1": "0",
            "downloadmd5sum1": "",
            "downloadsize1": "1",
        }
        entry = installer.install_item(item, paths=self.paths, manifest=self.manifest)
        self.assertEqual(len(calls), 1)
        expected = self.paths.archive_dir("icons") / "777-candy.zip"
        self.assertTrue(expected.is_file(), "archive conservée par catégorie")
        self.assertEqual(Path(entry.archive), expected)
        self.assertTrue((self.paths.icons_dir / "Candy" / "index.theme").is_file())

        # Deuxième installation : l'archive conservée est réutilisée, sans nouveau téléchargement.
        installer.install_item(item, paths=self.paths, manifest=self.manifest)
        self.assertEqual(len(calls), 1)
        reloaded = Manifest(self.paths.manifest_file)
        self.assertEqual(Path(reloaded.get(777).archive), expected)

    def test_install_local_file_detects_kind_and_copies_archive(self) -> None:
        source = make_zip(
            self.base / "MonTheme.zip",
            {
                "Mon-Theme/index.theme": b"[Desktop Entry]\nName=Mon-Theme\n",
                "Mon-Theme/gtk-3.0/gtk.css": b"/* css */",
            },
        )
        entry = installer.install_local_file(source, paths=self.paths, manifest=self.manifest)
        self.assertEqual(entry.kind, "gtk")
        self.assertTrue((self.paths.themes_dir / "Mon-Theme" / "gtk-3.0" / "gtk.css").is_file())
        archived = Path(entry.archive)
        self.assertTrue(archived.is_file())
        self.assertEqual(archived.parent, self.paths.archive_dir("gtk"))
        self.assertEqual(entry.version, "fichier local")

        ext = make_zip(
            self.base / "ext.zip",
            {"metadata.json": b'{"uuid": "demo@example.com", "name": "Demo"}'},
        )
        entry_ext = installer.install_local_file(ext, paths=self.paths, manifest=self.manifest)
        self.assertEqual(entry_ext.kind, "extensions")
        self.assertTrue((self.paths.extensions_dir / "demo@example.com" / "metadata.json").is_file())

        with self.assertRaises(installer.InstallError):
            installer.install_local_file(self.base / "absent.zip", paths=self.paths, manifest=self.manifest)


class ItemUpdateTests(FeatureTestBase):
    def _install_fake(self, item: dict, archive_name: str, files: dict[str, bytes]) -> installer.InstalledEntry:
        archive = make_zip(self.base / archive_name, files)
        return install_and_keep(archive, item, self.paths, self.manifest)

    def test_check_item_updates_ocs_and_ego(self) -> None:
        theme_item = {
            "id": 900,
            "name": "Old",
            "typeid": 135,
            "xdg_type": "gtk3_themes",
            "version": "1.0",
            "downloadlink1": "https://example.test/old.zip",
            "downloadname1": "old.zip",
            "downloadprice1": "0",
            "downloadmd5sum1": "aaa",
        }
        entry = self._install_fake(
            theme_item,
            "old.zip",
            {"Old/index.theme": b"Name=Old\n", "Old/gtk-3.0/gtk.css": b"/*v1*/"},
        )
        entry.version = "1.0"
        entry.download_md5 = "aaa"
        self.manifest.add(entry)

        ext_item = {
            "id": -55,
            "name": "Ext",
            "typeid": 156,
            "xdg_type": "gnome_shell_extensions",
            "version": "2",
            "downloadlink1": "https://example.test/ext.zip",
            "downloadname1": "demo@example.com.shell-extension.zip",
            "downloadprice1": "0",
            "_source": "ego",
            "_uuid": "demo@example.com",
        }
        entry_ext = self._install_fake(
            ext_item,
            "ext.zip",
            {"metadata.json": b'{"uuid": "demo@example.com"}'},
        )
        entry_ext.version = "2"
        entry_ext.download_md5 = ""
        self.manifest.add(entry_ext)

        class FakeOcs:
            def content(self, cid):
                self.cid = cid
                return {
                    "id": 900,
                    "name": "Old",
                    "typeid": 135,
                    "xdg_type": "gtk3_themes",
                    "version": "1.1",
                    "downloadlink1": "https://example.test/new.zip",
                    "downloadname1": "old.zip",
                    "downloadprice1": "0",
                    "downloadmd5sum1": "bbb",
                    "downloadsize1": "10",
                }

        class FakeEgo:
            def content(self, uuid):
                self.uuid = uuid
                return {
                    "id": -56,
                    "name": "Ext",
                    "typeid": 156,
                    "xdg_type": "gnome_shell_extensions",
                    "version": "3",
                    "downloadlink1": "https://example.test/ext3.zip",
                    "downloadname1": "demo@example.com.shell-extension.zip",
                    "downloadprice1": "0",
                    "_source": "ego",
                    "_uuid": "demo@example.com",
                }

        updates = installer.check_item_updates(self.paths, self.manifest, ocs_client=FakeOcs(), ego_client=FakeEgo())
        by_id = {u.entry.id: u for u in updates}
        self.assertIn(900, by_id)
        self.assertIn(-55, by_id)
        self.assertEqual(by_id[900].version, "1.1")
        self.assertEqual(by_id[900].download["md5"], "bbb")
        self.assertEqual(by_id[-55].version, "3")
        # Rien à mettre à jour quand le serveur renvoie la même version / le même md5.
        self.manifest.get(900).download_md5 = "bbb"
        self.manifest.get(900).version = "1.1"
        self.manifest.get(-55).version = "3"
        updates = installer.check_item_updates(self.paths, self.manifest, ocs_client=FakeOcs(), ego_client=FakeEgo())
        self.assertEqual(updates, [])


def install_and_keep(archive: Path, item: dict, paths: AppPaths, manifest: Manifest) -> installer.InstalledEntry:
    """Installe une archive locale et retourne l'entrée (sans téléchargement)."""
    kind = installer.detect_kind(item, "gtk")
    target = installer.archive_path_for(paths, kind, install_download_id(item), model_name(item.get("downloadname1", archive.name)))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(archive.read_bytes())
    download = {
        "name": item.get("downloadname1") or archive.name,
        "version": str(item.get("version") or ""),
        "url": item.get("downloadlink1", ""),
        "price": "0",
        "md5": str(item.get("downloadmd5sum1") or ""),
    }
    return installer.install_archive(archive, item, paths=paths, manifest=manifest, download=download, archive_path=target)


def install_download_id(item: dict) -> int:
    return int(item["id"])


def model_name(value: str) -> str:
    return Path(str(value)).name


class Gtk4LinkTests(unittest.TestCase):
    def test_gtk4_css_and_assets_are_linked_and_restored(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            home = base / "home"
            config_home = base / "config"
            theme_dir = home / ".local" / "share" / "themes" / "Nordic"
            (theme_dir / "gtk-4.0" / "assets").mkdir(parents=True)
            (theme_dir / "gtk-4.0" / "gtk.css").write_text("/* nordic */", encoding="utf-8")
            linked, message = system_config.link_gtk4_theme("Nordic", home=home, config_home=config_home)
            self.assertTrue(linked, message)
            css = config_home / "gtk-4.0" / "gtk.css"
            self.assertTrue(css.is_file())
            text = css.read_text(encoding="utf-8")
            self.assertTrue(text.startswith(system_config.GTK4_MARKER))
            self.assertIn("@import url(", text)
            assets = config_home / "gtk-4.0" / "assets"
            self.assertTrue(assets.is_symlink())
            self.assertEqual(assets.resolve(), (theme_dir / "gtk-4.0" / "assets").resolve())

            # Retour à Adwaita : nos fichiers sont retirés.
            linked, _msg = system_config.link_gtk4_theme("Adwaita", home=home, config_home=config_home)
            self.assertFalse(linked)
            self.assertFalse(css.exists())
            self.assertFalse(assets.exists() or assets.is_symlink())

            # Thème sans dossier gtk-4.0 : message clair, pas de gtk.css.
            old = home / ".local" / "share" / "themes" / "Old"
            (old / "gtk-3.0").mkdir(parents=True)
            linked, message = system_config.link_gtk4_theme("Old", home=home, config_home=config_home)
            self.assertFalse(linked)
            self.assertIn("gtk-4.0", message)
            self.assertFalse(css.exists())

    def test_apply_gtk_theme_reports_gtk4_link(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            home = base / "home"
            theme_dir = home / ".local" / "share" / "themes" / "Nordic"
            (theme_dir / "gtk-4.0").mkdir(parents=True)
            (theme_dir / "gtk-4.0" / "gtk.css").write_text("/* nordic */", encoding="utf-8")
            commands: list[list[str]] = []

            def runner(cmd, **kwargs):
                commands.append(list(cmd))
                return _Completed(0, "", "")

            result = system_config.apply_gtk_theme("Nordic", runner, home=home, config_home=base / "config")
            self.assertTrue(result.ok)
            self.assertIn("GTK 4", result.message)
            self.assertTrue((base / "config" / "gtk-4.0" / "gtk.css").is_file())
            self.assertTrue(any("gtk-theme" in " ".join(c) for c in commands))


class _Completed:
    def __init__(self, returncode: int, stdout: str, stderr: str) -> None:
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


class SnapshotTests(FeatureTestBase):
    def test_auto_snapshots_rotation_and_rollback(self) -> None:
        original_read = system_config.read_current
        original_apply = system_config.apply_setting

        class FakeCurrent:
            gtk = "Initial"
            shell = ""
            icons = "Adwaita"
            cursors = "Adwaita"
            wallpaper = ""
            wallpaper_options = "zoom"
            fonts = {}
            enabled_extensions = set()

        applied: list[tuple[str, str]] = []

        system_config.read_current = lambda runner=None: FakeCurrent()  # type: ignore[assignment]
        system_config.apply_setting = lambda kind, value, runner=None, options=None: (  # type: ignore[assignment]
            applied.append((kind, value)) or system_config.CommandResult(True, "ok")
        )
        self.addCleanup(setattr, system_config, "read_current", original_read)
        self.addCleanup(setattr, system_config, "apply_setting", original_apply)

        for index in range(7):
            presets.save_auto_snapshot(self.paths, self.manifest, self.config, f"modif {index}", keep=5)
        snapshots = presets.list_auto_snapshots(self.paths)
        self.assertEqual(len(snapshots), 5)
        self.assertEqual(snapshots[0].get("reason"), "modif 6")
        self.assertEqual(snapshots[-1].get("reason"), "modif 2")

        preset = {
            "format": presets.PRESET_FORMAT,
            "version": 1,
            "name": "Test",
            "settings": {"gtk": "Nordic", "shell": ""},
        }
        result = presets.apply_preset(preset, self.paths, self.manifest, self.config)
        self.assertTrue(result.ok)
        self.assertIn(("gtk", "Nordic"), applied)
        # L'application d'un preset a créé un point de restauration de plus.
        self.assertEqual(presets.list_auto_snapshots(self.paths)[0].get("reason"), "preset « Test »")

        applied.clear()
        result = presets.restore_auto_snapshot(self.paths, self.manifest, self.config)
        self.assertTrue(result.ok)
        self.assertIn(("gtk", "Initial"), applied)

        # Le point de restauration manuel n'est pas créé si auto_snapshot est désactivé.
        self.config.auto_snapshot = False
        before = len(presets.list_auto_snapshots(self.paths))
        presets.apply_preset(preset, self.paths, self.manifest, self.config)
        self.assertEqual(len(presets.list_auto_snapshots(self.paths)), before)


class DownloadManagerTests(FeatureTestBase):
    def _make_item_archive(self) -> bytes:
        return make_zip(
            self.base / "dl.zip",
            {"Nice/index.theme": b"[Icon Theme]\nName=Nice\n", "Nice/apps/a.svg": b"<svg/>"},
        ).read_bytes()

    def test_queue_persist_download_and_install_from_archive(self) -> None:
        archive_bytes = self._make_item_archive()

        class FakeOcs:
            def content(self, cid):
                return {
                    "id": int(cid),
                    "name": "Nice icons",
                    "typeid": 132,
                    "xdg_type": "icons",
                    "version": "1.0",
                    "downloadlink1": "https://example.test/nice.zip",
                    "downloadname1": "nice.zip",
                    "downloadprice1": "0",
                    "downloadmd5sum1": "",
                    "downloadsize1": "1",
                    "download_version1": "1.0",
                }

        class NoNetworkEgo:
            def content(self, uuid):  # pragma: no cover - ne doit pas être appelé
                raise AssertionError("pas d'appel réseau attendu")

        original = installer.download_file

        def fake_download(url, dest, **kwargs):
            progress = kwargs.get("progress")
            for step in (0.3, 0.7, 1.0):
                if progress:
                    progress(step, f"Téléchargement… {int(step * 100)} %")
            Path(dest).parent.mkdir(parents=True, exist_ok=True)
            Path(dest).write_bytes(archive_bytes)

        installer.download_file = fake_download  # type: ignore[assignment]
        self.addCleanup(setattr, installer, "download_file", original)

        manager = downloads.DownloadManager(self.paths, self.config, manifest=self.manifest, ocs_client=FakeOcs(), ego_client=NoNetworkEgo())
        events: list[tuple[str, str]] = []
        manager.add_listener(lambda task, event, _m: events.append((task.key, event)))

        item = {"id": 1234, "name": "Nice icons", "typeid": 132, "xdg_type": "icons", "downloadlink1": "x", "downloadname1": "nice.zip"}
        download = {"name": "nice.zip", "url": "https://example.test/nice.zip", "price": "0", "size_kb": 1, "version": "1.0", "md5": ""}
        task = manager.add(item, "icons", download)
        task2 = manager.add(item, "icons", download)
        self.assertEqual(task.key, task2.key)
        self.assertEqual(len(manager.tasks()), 1)
        self.assertTrue(manager.queue_file.is_file())

        # Rechargement depuis le disque : la file est conservée.
        reloaded = downloads.DownloadManager(self.paths, self.config, manifest=self.manifest, ocs_client=FakeOcs(), ego_client=NoNetworkEgo())
        self.assertEqual(len(reloaded.tasks()), 1)
        self.assertEqual(reloaded.tasks()[0].status, "queued")
        manager = reloaded
        manager.add_listener(lambda task, event, _m: events.append((task.key, event)))

        manager.start_all()
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            current = manager.get(task.key)
            if current is not None and current.status in {"done", "error"}:
                break
            time.sleep(0.02)
        current = manager.get(task.key)
        self.assertIsNotNone(current)
        assert current is not None
        self.assertEqual(current.status, "done", current.message)
        self.assertEqual(current.progress, 1.0)
        self.assertTrue(Path(current.archive).is_file())
        self.assertEqual(Path(current.archive).parent, self.paths.archive_dir("icons"))
        self.assertIn((task.key, "done"), events)

        # Installation depuis l'archive conservée, sans réseau.
        entry = manager.install_task_sync(task.key)
        self.assertEqual(entry.kind, "icons")
        self.assertTrue((self.paths.icons_dir / "Nice" / "index.theme").is_file())
        self.assertTrue(manager.get(task.key).installed)
        self.assertEqual(manager.install_done(), [])
        self.assertEqual(len(manager.stored_archives()), 1)

        # Impossible de retirer un élément en cours de téléchargement, possible sinon.
        self.assertTrue(manager.remove(task.key))
        self.assertEqual(manager.tasks(), [])

    def test_task_failure_marks_error_and_retry(self) -> None:
        class BrokenOcs:
            def content(self, cid):
                raise RuntimeError("Serveur injoignable")

        manager = downloads.DownloadManager(self.paths, self.config, manifest=self.manifest, ocs_client=BrokenOcs())
        item = {"id": 4, "name": "Broken", "typeid": 135, "xdg_type": "gtk3_themes"}
        task = manager.add(item, "gtk", {"name": "broken.tar.xz", "price": "0"})
        manager.start_all()
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and manager.get(task.key).status != "error":
            time.sleep(0.02)
        current = manager.get(task.key)
        self.assertEqual(current.status, "error")
        self.assertIn("Serveur", current.message)
        self.assertTrue(manager.retry(task.key))
        self.assertEqual(manager.get(task.key).status, "queued")
        manager.clear_finished()
        # "queued" n'est pas considéré comme terminé
        self.assertIsNotNone(manager.get(task.key))


class UpdateReliabilityTests(unittest.TestCase):
    def test_update_cache_avoids_repeated_github_calls(self) -> None:
        original = updater.fetch_latest_release
        calls: list[str] = []

        def fake_fetch(repo=updater.GITHUB_REPO, timeout=20.0):
            calls.append(repo)
            return {
                "tag_name": "v9.0.0",
                "name": "9.0.0",
                "body": "Notes",
                "html_url": "https://github.com/x/y/releases/tag/v9.0.0",
                "assets": [{"name": "fedora-theme-studio-9.0.0.zip", "browser_download_url": "https://dl/app.zip", "size": 10}],
            }

        updater.fetch_latest_release = fake_fetch  # type: ignore[assignment]
        self.addCleanup(setattr, updater, "fetch_latest_release", original)
        with tempfile.TemporaryDirectory() as tmp:
            cache_dir = Path(tmp)
            first = updater.check_for_update(current="1.0.0", cache_dir=cache_dir)
            second = updater.check_for_update(current="1.0.0", cache_dir=cache_dir)
            self.assertEqual(first.version if first else None, "9.0.0")
            self.assertEqual(second.version if second else None, "9.0.0")
            self.assertEqual(len(calls), 1)
            self.assertTrue((cache_dir / "update-check.json").is_file())
            # Une autre version installée ignore le cache.
            updater.check_for_update(current="2.0.0", cache_dir=cache_dir)
            self.assertEqual(len(calls), 2)

            # En cas d'erreur réseau, le cache expiré pour la même version est réutilisé.
            (cache_dir / "update-check.json").write_text('{"checked_at": 0, "current": "1.0.0", "info": null}', encoding="utf-8")

            def broken(repo=updater.GITHUB_REPO, timeout=20.0):
                raise updater.UpdateError("Impossible de joindre GitHub : hors ligne")

            updater.fetch_latest_release = broken  # type: ignore[assignment]
            # cache = null pour cette version : l'erreur remonte normalement
            with self.assertRaises(updater.UpdateError):
                updater.check_for_update(current="1.0.0", cache_dir=cache_dir)

    def test_atom_fallback_when_api_is_rate_limited(self) -> None:
        original_fetch = updater.fetch_latest_release
        original_main = updater._fetch_main_version
        original_atom = getattr(updater, "fetch_latest_tag_from_atom", None)

        def limited(repo=updater.GITHUB_REPO, timeout=20.0):
            raise updater.UpdateError("Limite de l'API GitHub atteinte. Réessayez plus tard.")

        def fake_atom(repo=updater.GITHUB_REPO, timeout=15.0):
            return ("v9.1.0", "https://github.com/x/y/releases/tag/v9.1.0", "Notes Atom")

        updater.fetch_latest_release = limited  # type: ignore[assignment]
        updater._fetch_main_version = lambda repo=updater.GITHUB_REPO, timeout=15.0, branch="main": "0.1.0"  # type: ignore[assignment]
        if original_atom is not None:
            updater.fetch_latest_tag_from_atom = fake_atom  # type: ignore[assignment]
        try:
            if original_atom is None:
                self.skipTest("flux Atom absent")
            info = updater.check_for_update(current="1.0.0")
            self.assertIsNotNone(info)
            assert info is not None
            self.assertEqual(info.version, "9.1.0")
            self.assertIn("tags/v9.1.0.zip", info.asset_url)
            self.assertIsNone(updater.check_for_update(current="9.1.0"))
        finally:
            updater.fetch_latest_release = original_fetch  # type: ignore[assignment]
            updater._fetch_main_version = original_main  # type: ignore[assignment]
            if original_atom is not None:
                updater.fetch_latest_tag_from_atom = original_atom  # type: ignore[assignment]


class ImmutableSystemTests(unittest.TestCase):
    def test_rpm_ostree_command_on_silverblue(self) -> None:
        original = dependencies.is_immutable_system
        dependencies.is_immutable_system = lambda: True  # type: ignore[assignment]
        self.addCleanup(setattr, dependencies, "is_immutable_system", original)
        command = dependencies.install_command(["gtk4", "libadwaita"], prefix=["pkexec"])
        self.assertEqual(
            command,
            ["pkexec", "rpm-ostree", "install", "--idempotent", "--allow-inactive", "gtk4", "libadwaita"],
        )
        self.assertIn("rpm-ostree", dependencies.manual_help())


class TrashTests(FeatureTestBase):
    def test_remove_unmanaged_uses_trash_when_available(self) -> None:
        target = self.paths.icons_dir / "Detected"
        target.mkdir(parents=True)
        (target / "index.theme").write_text("[Icon Theme]\n", encoding="utf-8")
        original = installer.trash_path
        moved: list[str] = []

        def fake_trash(path):
            moved.append(str(path))
            import shutil

            shutil.rmtree(path)
            return True

        installer.trash_path = fake_trash  # type: ignore[assignment]
        self.addCleanup(setattr, installer, "trash_path", original)
        name = scanner.remove_unmanaged(str(target), self.paths, trash=True)
        self.assertEqual(name, "Detected")
        self.assertEqual(moved, [str(target)])
        self.assertFalse(target.exists())

        # Si la corbeille refuse, suppression classique.
        again = self.paths.icons_dir / "Detected2"
        again.mkdir(parents=True)
        installer.trash_path = lambda path: False  # type: ignore[assignment]
        scanner.remove_unmanaged(str(again), self.paths, trash=True)
        self.assertFalse(again.exists())


class DiagnosticsTests(FeatureTestBase):
    def test_desktop_state_and_compatibility(self) -> None:
        class FakeCompleted:
            def __init__(self, rc, out):
                self.returncode = rc
                self.stdout = out
                self.stderr = ""

        def runner(cmd, **kwargs):
            joined = " ".join(cmd)
            if "gnome-shell --version" in joined:
                return FakeCompleted(0, "GNOME Shell 49.1\n")
            if "gtk-theme" in joined:
                return FakeCompleted(0, "'Adwaita'\n")
            if "gnome-extensions list" in joined:
                return FakeCompleted(0, "user-theme@gnome-shell-extensions.gcampax.github.com\n")
            if "rpm-ostree" in joined or "which" in joined:
                return FakeCompleted(1, "")
            return FakeCompleted(1, "")

        theme = self.paths.themes_dir / "Demo"
        (theme / "gtk-3.0").mkdir(parents=True)
        (theme / "index.theme").write_text("Name=Demo\n", encoding="utf-8")
        state = diagnostics.desktop_state(
            self.paths, home=self.base / "home", config_home=self.base / "config", runner=runner, vte_available=False
        )
        keys = {c.key for c in state.checks}
        self.assertIn("gnome_version", keys)
        self.assertIn("gsettings", keys)
        self.assertIn("archives", keys)
        self.assertEqual(state.gnome_version, "49")
        self.assertTrue(state.summary)
        by_key = {c.key: c for c in state.checks}
        self.assertEqual(by_key["gnome_version"].status, "ok")
        self.assertEqual(by_key["user_themes"].status, "ok")
        self.assertEqual(by_key["vte"].status, "warn")

        # Archive conservée comptée
        keep = self.paths.archive_dir("gtk") / "1-demo.zip"
        keep.parent.mkdir(parents=True, exist_ok=True)
        keep.write_bytes(b"PK\x03\x04" + b"0" * 2048)
        state = diagnostics.desktop_state(
            self.paths, home=self.base / "home", config_home=self.base / "config", runner=runner, vte_available=True
        )
        archives_check = {c.key: c for c in state.checks}["archives"]
        self.assertIn("1", archives_check.detail)

        status, message = diagnostics.compatibility({"shell_version_map": {"45": {}, "46": {}}}, "extensions", "49")
        self.assertEqual(status, "incompatible")
        self.assertIn("49", message)
        status, _message = diagnostics.compatibility({"shell_version_map": {"49": {}}}, "extension", "49")
        self.assertEqual(status, "compatible")
        status, _message = diagnostics.compatibility({}, "extensions", "49")
        self.assertEqual(status, "unknown")
        status, _message = diagnostics.compatibility({"shell_version_map": {"45": {}}}, "gtk", "49")
        self.assertEqual(status, "compatible")


class RpmUpdateTests(unittest.TestCase):
    def _release(self, assets: list[dict]) -> dict:
        return {
            "tag_name": "v9.0.0",
            "name": "9.0.0",
            "body": "Notes",
            "html_url": "https://github.com/x/y/releases/tag/v9.0.0",
            "assets": assets,
        }

    def test_check_for_update_exposes_rpm_asset_and_cache(self) -> None:
        original = updater.fetch_latest_release
        assets = [
            {"name": "Source code (zip)", "browser_download_url": "https://dl/src.zip"},
            {"name": "fedora-theme-studio-9.0.0.zip", "browser_download_url": "https://dl/app.zip", "size": 10},
            {"name": "fedora-theme-studio-latest.zip", "browser_download_url": "https://dl/latest.zip", "size": 10},
            {"name": "fedora-theme-studio-9.0.0.rpm", "browser_download_url": "https://dl/app.rpm", "size": 20},
            {"name": "fedora-theme-studio-latest.rpm", "browser_download_url": "https://dl/latest.rpm", "size": 21},
        ]
        updater.fetch_latest_release = lambda repo=updater.GITHUB_REPO, timeout=20.0: self._release(assets)  # type: ignore[assignment]
        self.addCleanup(setattr, updater, "fetch_latest_release", original)
        with tempfile.TemporaryDirectory() as tmp:
            cache_dir = Path(tmp)
            info = updater.check_for_update(current="1.0.0", cache_dir=cache_dir, use_cache=False)
            assert info is not None
            self.assertEqual(info.asset_name, "fedora-theme-studio-9.0.0.zip")
            self.assertEqual(info.rpm_url, "https://dl/app.rpm")
            self.assertEqual(info.rpm_name, "fedora-theme-studio-9.0.0.rpm")
            self.assertEqual(info.rpm_size, 20)
            cached = updater.check_for_update(current="1.0.0", cache_dir=cache_dir, use_cache=True)
            assert cached is not None
            self.assertEqual(cached.rpm_url, "https://dl/app.rpm")
            self.assertEqual((cached.rpm_name, cached.rpm_size), ("fedora-theme-studio-9.0.0.rpm", 20))
            # Release avec seulement le nom fixe « latest » : le RPM est quand même trouvé.
            only_latest = [assets[1], assets[4]]
            updater.fetch_latest_release = lambda repo=updater.GITHUB_REPO, timeout=20.0: self._release(only_latest)  # type: ignore[assignment]
            info2 = updater.check_for_update(current="1.0.0", cache_dir=Path(tmp) / "c2", use_cache=False)
            assert info2 is not None
            self.assertEqual(info2.rpm_name, "fedora-theme-studio-latest.rpm")
            self.assertEqual(info2.rpm_url, "https://dl/latest.rpm")
            # Release sans RPM : champ vide.
            no_rpm = [assets[1]]
            updater.fetch_latest_release = lambda repo=updater.GITHUB_REPO, timeout=20.0: self._release(no_rpm)  # type: ignore[assignment]
            info3 = updater.check_for_update(current="1.0.0", cache_dir=Path(tmp) / "c3", use_cache=False)
            assert info3 is not None
            self.assertEqual(info3.rpm_url, "")

    def test_download_rpm_update_from_release_url(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            source = base / "source.rpm"
            source.write_bytes(b"rpm-content")
            release = updater.ReleaseInfo(
                version="9.0.0",
                tag="v9.0.0",
                name="9.0.0",
                notes="",
                page_url="",
                asset_url="https://dl/app.zip",
                asset_name="fedora-theme-studio-9.0.0.zip",
                asset_size=10,
                rpm_url=source.as_uri(),
                rpm_name="fedora-theme-studio-9.0.0.rpm",
                rpm_size=len(b"rpm-content"),
            )
            steps: list[float] = []
            dest = updater.download_rpm_update(release, base / "dl", progress=lambda f, _m: steps.append(f))
            self.assertEqual(dest.name, "fedora-theme-studio-9.0.0.rpm")
            self.assertEqual(dest.read_bytes(), b"rpm-content")
            self.assertEqual(steps[-1], 1.0)
            self.assertFalse(dest.with_name(dest.name + ".part").exists())
            # Sans RPM dans la release : erreur claire.
            no_rpm = updater.ReleaseInfo("9.0.0", "v9.0.0", "9.0.0", "", "", "https://dl/app.zip", "a.zip", 10)
            with self.assertRaises(updater.UpdateError):
                updater.download_rpm_update(no_rpm, base / "dl2")

    def test_rpm_install_command_and_install(self) -> None:
        rpm = "/tmp/fedora-theme-studio-9.0.0.rpm"
        self.assertEqual(
            updater.rpm_install_command(rpm, prefix=["pkexec"], immutable=False),
            ["pkexec", "dnf", "install", "-y", rpm],
        )
        self.assertEqual(
            updater.rpm_install_command(rpm, prefix=["pkexec"], immutable=True),
            ["pkexec", "rpm-ostree", "install", "--idempotent", "--allow-inactive", rpm],
        )
        self.assertEqual(updater.rpm_install_command(rpm, prefix=[], immutable=False), ["dnf", "install", "-y", rpm])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "fedora-theme-studio-9.0.0.rpm"
            path.write_bytes(b"rpm")
            calls: list[list[str]] = []

            def ok(command, check=False):
                calls.append(list(command))
                return _Completed(0, "", "")

            self.assertEqual(updater.install_rpm_update(path, runner=ok, prefix=[], immutable=False), "installed")
            self.assertEqual(calls[0], ["dnf", "install", "-y", str(path)])
            self.assertEqual(updater.install_rpm_update(path, runner=ok, prefix=["pkexec"], immutable=True), "reboot")
            self.assertEqual(
                calls[1], ["pkexec", "rpm-ostree", "install", "--idempotent", "--allow-inactive", str(path)]
            )

            def refused(command, check=False):
                return _Completed(1, "", "refusé")

            with self.assertRaises(updater.UpdateError):
                updater.install_rpm_update(path, runner=refused, prefix=[], immutable=False)
            with self.assertRaises(updater.UpdateError):
                updater.install_rpm_update(Path(tmp) / "absent.rpm", runner=ok, prefix=[], immutable=False)

    def test_is_rpm_install_and_workflow_latest_assets(self) -> None:
        self.assertTrue(updater.is_rpm_install(Path("/usr/share/fedora-theme-studio")))
        self.assertFalse(updater.is_rpm_install(Path("/tmp/repo")))
        self.assertFalse(updater.is_rpm_install(Path("/home/user/.local/share/fedora-theme-studio/app")))
        workflow = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
        for name in (
            "fedora-theme-studio-latest.zip",
            "fedora-theme-studio-latest.rpm",
            "steps.version.outputs.asset",
            "steps.version.outputs.rpm",
        ):
            self.assertIn(name, workflow)


if __name__ == "__main__":
    unittest.main()
