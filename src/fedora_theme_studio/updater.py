"""Mise à jour automatique depuis les releases GitHub (archive minimale)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Sequence

from . import __app_id__, __version__
from .config import APP_STATE_DIR_NAME, GITHUB_REPO, USER_AGENT

Progress = Callable[[float, str], None]

REQUIRED_MEMBERS = (
    "src/fedora_theme_studio/__init__.py",
    "src/fedora_theme_studio/__main__.py",
    "bin/fedora-theme-studio",
)


class UpdateError(RuntimeError):
    """Erreur pendant la recherche ou l'installation d'une mise à jour."""


@dataclass(frozen=True)
class ReleaseInfo:
    version: str
    tag: str
    name: str
    notes: str
    page_url: str
    asset_url: str
    asset_name: str
    asset_size: int
    rpm_url: str = ""
    rpm_name: str = ""
    rpm_size: int = 0


def parse_version(value: str) -> tuple[int, ...]:
    """Convertit 'v1.2.3' ou '1.2.3-beta' en tuple comparable."""
    match = re.search(r"(\d+)(?:\.(\d+))?(?:\.(\d+))?", str(value or ""))
    if not match:
        return (0,)
    parts = [int(p) if p is not None else 0 for p in match.groups()]
    return tuple(parts)


def is_newer(candidate: str, current: str = __version__) -> bool:
    a, b = parse_version(candidate), parse_version(current)
    length = max(len(a), len(b))
    a += (0,) * (length - len(a))
    b += (0,) * (length - len(b))
    return a > b


def _asset_name(version: str) -> str:
    return f"fedora-theme-studio-{version}.zip"


def _github_headers() -> dict[str, str]:
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _find_release_asset(release: dict, version: str) -> dict | None:
    assets = release.get("assets") or []
    expected = _asset_name(version)
    for asset in assets:
        name = str(asset.get("name") or "")
        if name == expected and asset.get("browser_download_url"):
            return asset
    # Sinon, première archive zip d'application (jamais les sources complètes).
    for asset in assets:
        name = str(asset.get("name") or "").lower()
        if name.startswith("fedora-theme-studio") and name.endswith(".zip") and asset.get("browser_download_url"):
            return asset
    return None


def _find_rpm_asset(release: dict, version: str) -> dict | None:
    """Cherche la pièce jointe RPM de la release (nom versionné, puis nom fixe « latest »)."""
    assets = release.get("assets") or []
    for wanted in (f"fedora-theme-studio-{version}.rpm", f"fedora-theme-studio-latest.rpm"):
        for asset in assets:
            if str(asset.get("name") or "") == wanted and asset.get("browser_download_url"):
                return asset
    return None


def fetch_latest_release(repo: str = GITHUB_REPO, timeout: float = 20.0) -> dict:
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    req = urllib.request.Request(url, headers=_github_headers())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise UpdateError("Aucune release GitHub n'est publiée pour le moment.") from exc
        if exc.code == 403:
            raise UpdateError("Limite de l'API GitHub atteinte. Réessayez plus tard.") from exc
        raise UpdateError(f"GitHub a répondu avec le code HTTP {exc.code}.") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise UpdateError(f"Impossible de joindre GitHub : {exc}") from exc
    except ValueError as exc:
        raise UpdateError("Réponse GitHub illisible.") from exc
    if not isinstance(payload, dict) or not payload.get("tag_name"):
        raise UpdateError("Release GitHub invalide.")
    return payload


def _fetch_main_version(repo: str = GITHUB_REPO, timeout: float = 15.0, branch: str = "main") -> str:
    """Lit la version de l'application dans la branche principale du dépôt."""
    text = ""
    # 1) API GitHub (contenu toujours à jour, sans cache CDN).
    api_url = f"https://api.github.com/repos/{repo}/contents/src/fedora_theme_studio/__init__.py?ref={branch}"
    headers = _github_headers()
    headers["Accept"] = "application/vnd.github.raw"
    req = urllib.request.Request(api_url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            text = resp.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        text = ""
    if not text:
        # 2) Repli : fichier brut de la branche.
        raw_url = f"https://raw.githubusercontent.com/{repo}/{branch}/src/fedora_theme_studio/__init__.py"
        req = urllib.request.Request(raw_url, headers={"User-Agent": USER_AGENT, "Accept": "text/plain"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                text = resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            raise UpdateError(f"GitHub a répondu avec le code HTTP {exc.code}.") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise UpdateError(f"Impossible de joindre GitHub : {exc}") from exc
    match = re.search(r'__version__\s*=\s*["\']([^"\']+)["\']', text)
    if not match:
        raise UpdateError("Version introuvable dans le dépôt GitHub.")
    return match.group(1)


def _repository_update(repo: str, version: str, current: str, tag: str = "main") -> ReleaseInfo | None:
    """Mise à jour depuis une étiquette ou la branche main (sans release GitHub publiée)."""
    if not is_newer(version, current):
        return None
    if tag == "main":
        asset_url = f"https://github.com/{repo}/archive/refs/heads/main.zip"
        name = f"Version {version} (branche main)"
        notes = "Mise à jour récupérée depuis la branche principale du dépôt GitHub."
        page_url = f"https://github.com/{repo}"
    else:
        asset_url = f"https://github.com/{repo}/archive/refs/tags/{tag}.zip"
        name = f"Version {version}"
        notes = "Mise à jour récupérée depuis l'étiquette GitHub."
        page_url = f"https://github.com/{repo}/releases/tag/{tag}"
    return ReleaseInfo(
        version=version,
        tag=tag,
        name=name,
        notes=notes,
        page_url=page_url,
        asset_url=asset_url,
        asset_name=_asset_name(version),
        asset_size=0,
    )


def _fallback_update(repo: str, current: str, timeout: float) -> ReleaseInfo | None:
    """Aucune release publiée : vérifie les étiquettes puis la branche main."""
    tags_url = f"https://api.github.com/repos/{repo}/tags?per_page=30"
    try:
        req = urllib.request.Request(tags_url, headers=_github_headers())
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            tags = json.loads(resp.read().decode("utf-8", errors="replace"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        tags = []
    best_tag = ""
    best_version = ""
    if isinstance(tags, list):
        for entry in tags:
            tag_name = str((entry or {}).get("name") or "")
            version = tag_name.lstrip("vV")
            if is_newer(version, best_version or "0"):
                best_tag, best_version = tag_name, version
    if best_tag and is_newer(best_version, current):
        return _repository_update(repo, best_version, current, tag=best_tag)
    version = _fetch_main_version(repo=repo, timeout=timeout)
    return _repository_update(repo, version, current, tag="main")


CACHE_SECONDS = 600


def _release_to_dict(info: ReleaseInfo | None) -> dict | None:
    if info is None:
        return None
    return {
        "version": info.version,
        "tag": info.tag,
        "name": info.name,
        "notes": info.notes,
        "page_url": info.page_url,
        "asset_url": info.asset_url,
        "asset_name": info.asset_name,
        "asset_size": info.asset_size,
        "rpm_url": info.rpm_url,
        "rpm_name": info.rpm_name,
        "rpm_size": info.rpm_size,
    }


def _release_from_dict(raw: dict | None) -> ReleaseInfo | None:
    if not isinstance(raw, dict) or not raw.get("version"):
        return None
    try:
        return ReleaseInfo(
            version=str(raw.get("version") or ""),
            tag=str(raw.get("tag") or ""),
            name=str(raw.get("name") or ""),
            notes=str(raw.get("notes") or ""),
            page_url=str(raw.get("page_url") or ""),
            asset_url=str(raw.get("asset_url") or ""),
            asset_name=str(raw.get("asset_name") or ""),
            asset_size=int(raw.get("asset_size") or 0),
            rpm_url=str(raw.get("rpm_url") or ""),
            rpm_name=str(raw.get("rpm_name") or ""),
            rpm_size=int(raw.get("rpm_size") or 0),
        )
    except (TypeError, ValueError):
        return None


def _read_update_cache(cache_dir: Path | None, current: str) -> tuple[dict | None, bool]:
    """Retourne (données du cache, cache encore valide)."""
    if cache_dir is None:
        return None, False
    path = Path(cache_dir) / "update-check.json"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, False
    if not isinstance(raw, dict) or str(raw.get("current") or "") != str(current):
        return None, False
    try:
        checked_at = float(raw.get("checked_at") or 0)
    except (TypeError, ValueError):
        return None, False
    import time

    fresh = (time.time() - checked_at) < CACHE_SECONDS
    return raw, fresh


def _write_update_cache(cache_dir: Path | None, current: str, info: ReleaseInfo | None) -> None:
    if cache_dir is None:
        return
    import time

    path = Path(cache_dir) / "update-check.json"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "checked_at": time.time(),
            "current": str(current),
            "info": _release_to_dict(info),
            "error": "",
        }
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
    except OSError:
        pass


def fetch_latest_tag_from_atom(repo: str = GITHUB_REPO, timeout: float = 15.0) -> tuple[str, str, str]:
    """Lit la dernière release dans le flux Atom GitHub (sans limite d'API).

    Retourne (tag, page_url, notes). Lève UpdateError si le flux est illisible.
    """
    import xml.etree.ElementTree as ET

    url = f"https://github.com/{repo}/releases.atom"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/atom+xml"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            text = resp.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise UpdateError(f"Impossible de joindre le flux GitHub : {exc}") from exc
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise UpdateError("Flux Atom GitHub illisible.") from exc
    ns = "{http://www.w3.org/2005/Atom}"
    entry = root.find(f"{ns}entry")
    if entry is None:
        raise UpdateError("Aucune release dans le flux GitHub.")
    title = (entry.findtext(f"{ns}title") or "").strip()
    page_url = ""
    for link in entry.findall(f"{ns}link"):
        if (link.get("rel") or "alternate") == "alternate" and link.get("href"):
            page_url = link.get("href") or ""
            break
    tag = ""
    if "releases/tag/" in page_url:
        tag = page_url.split("releases/tag/", 1)[1].strip("/")
    if not tag:
        tag = title
    if not tag:
        raise UpdateError("Étiquette introuvable dans le flux GitHub.")
    notes = ""
    content = entry.find(f"{ns}content")
    if content is not None and content.text:
        notes = content.text.strip()[:2000]
    if not page_url and tag.startswith("v"):
        page_url = f"https://github.com/{repo}/releases/tag/{tag}"
    return tag, page_url, notes


def _atom_update(repo: str, current: str, timeout: float) -> ReleaseInfo | None:
    """Repli : cherche une version plus récente via le flux Atom des releases."""
    tag, page_url, notes = fetch_latest_tag_from_atom(repo=repo, timeout=timeout)
    version = tag.lstrip("vV")
    if not is_newer(version, current):
        return None
    info = _repository_update(repo, version, current, tag=tag)
    if info is None:
        return None
    return ReleaseInfo(
        version=info.version,
        tag=tag,
        name=f"Version {version}",
        notes=notes,
        page_url=page_url or info.page_url,
        asset_url=info.asset_url,
        asset_name=info.asset_name,
        asset_size=0,
    )


def _check_for_update_remote(repo: str, current: str, timeout: float) -> ReleaseInfo | None:
    """Vérification réseau réelle : release GitHub, puis flux Atom, puis branche main."""
    try:
        release = fetch_latest_release(repo=repo, timeout=timeout)
    except UpdateError as exc:
        message = str(exc)
        if "Aucune release" in message:
            # Aucune release : ancien repli (étiquettes puis branche main), puis flux Atom.
            try:
                return _fallback_update(repo, current, timeout)
            except UpdateError:
                return _atom_update(repo, current, timeout)
        if "Limite" in message:
            # Limite de l'API GitHub : le flux Atom n'a pas cette limite.
            return _atom_update(repo, current, timeout)
        raise
    tag = str(release.get("tag_name") or "")
    version = tag.lstrip("vV")
    if not is_newer(version, current):
        return None
    asset = _find_release_asset(release, version)
    if asset is None:
        # Release sans archive jointe : on prend l'archive de l'étiquette.
        return _repository_update(repo, version, current, tag=tag)
    rpm = _find_rpm_asset(release, version)
    return ReleaseInfo(
        version=version,
        tag=tag,
        name=str(release.get("name") or tag),
        notes=str(release.get("body") or ""),
        page_url=str(release.get("html_url") or f"https://github.com/{repo}/releases/latest"),
        asset_url=str(asset.get("browser_download_url") or ""),
        asset_name=str(asset.get("name") or _asset_name(version)),
        asset_size=int(asset.get("size") or 0),
        rpm_url=str(rpm.get("browser_download_url") or "") if rpm else "",
        rpm_name=str(rpm.get("name") or "") if rpm else "",
        rpm_size=int(rpm.get("size") or 0) if rpm else 0,
    )


def check_for_update(
    repo: str = GITHUB_REPO,
    current: str = __version__,
    timeout: float = 20.0,
    cache_dir: Path | None = None,
    use_cache: bool = True,
) -> ReleaseInfo | None:
    """Retourne la mise à jour à installer (release GitHub, étiquette ou branche main).

    Si cache_dir est fourni, le résultat est mis en cache 10 minutes (update-check.json).
    En cas d'erreur réseau, un cache plus ancien pour la même version est utilisé s'il existe.
    """
    cached, fresh = _read_update_cache(cache_dir, current)
    if use_cache and fresh and cached is not None:
        return _release_from_dict(cached.get("info"))
    try:
        info = _check_for_update_remote(repo, current, timeout)
    except UpdateError:
        if cached is not None:
            info = _release_from_dict(cached.get("info"))
            if info is not None:
                return info
        raise
    _write_update_cache(cache_dir, current, info)
    return info


def download_update(release: ReleaseInfo, dest_dir: Path, progress: Progress | None = None) -> Path:
    """Télécharge uniquement l'archive de l'application (sans doc ni dépôt complet)."""
    report = progress or (lambda _f, _m: None)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / re.sub(r"[^A-Za-z0-9._-]", "_", release.asset_name)
    part = dest.with_name(dest.name + ".part")
    report(0.0, f"Téléchargement de la mise à jour {release.version}…")
    req = urllib.request.Request(release.asset_url, headers=_github_headers())
    try:
        with urllib.request.urlopen(req, timeout=45.0) as resp, part.open("wb") as fh:
            total = int(resp.headers.get("Content-Length") or release.asset_size or 0)
            done = 0
            while True:
                chunk = resp.read(262144)
                if not chunk:
                    break
                fh.write(chunk)
                done += len(chunk)
                fraction = (done / total) if total > 0 else 0.0
                report(fraction, f"Mise à jour {release.version}… {done / 1048576:.1f} Mo")
        part.replace(dest)
    except urllib.error.HTTPError as exc:
        part.unlink(missing_ok=True)
        raise UpdateError(f"Téléchargement de la mise à jour refusé (HTTP {exc.code}).") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        part.unlink(missing_ok=True)
        raise UpdateError(f"Échec du téléchargement de la mise à jour : {exc}") from exc
    report(1.0, "Mise à jour téléchargée")
    return dest


RPM_INSTALL_ROOT = Path("/usr/share/fedora-theme-studio")


def is_rpm_install(app_root: Path | None = None) -> bool:
    """Vrai si l'application en cours d'exécution vient du paquet RPM système (/usr/share)."""
    root = Path(app_root) if app_root is not None else current_app_root()
    if root is None:
        return False
    try:
        return root.resolve() == RPM_INSTALL_ROOT.resolve()
    except OSError:
        return False


def download_rpm_update(release: ReleaseInfo, dest_dir: Path, progress: Progress | None = None) -> Path:
    """Télécharge le paquet RPM de la mise à jour (pièce jointe de la release)."""
    report = progress or (lambda _f, _m: None)
    if not release.rpm_url:
        raise UpdateError(
            f"La release {release.tag or release.version} ne contient pas de paquet RPM "
            f"(fedora-theme-studio-{release.version}.rpm)."
        )
    dest_dir.mkdir(parents=True, exist_ok=True)
    name = release.rpm_name or f"fedora-theme-studio-{release.version}.rpm"
    if not name.endswith(".rpm"):
        name += ".rpm"
    dest = dest_dir / re.sub(r"[^A-Za-z0-9._-]", "_", name)
    part = dest.with_name(dest.name + ".part")
    report(0.0, f"Téléchargement du paquet RPM {release.version}…")
    req = urllib.request.Request(release.rpm_url, headers=_github_headers())
    try:
        with urllib.request.urlopen(req, timeout=60.0) as resp, part.open("wb") as fh:
            total = int(resp.headers.get("Content-Length") or release.rpm_size or 0)
            done = 0
            while True:
                chunk = resp.read(262144)
                if not chunk:
                    break
                fh.write(chunk)
                done += len(chunk)
                fraction = (done / total) if total > 0 else 0.0
                report(fraction, f"Paquet RPM {release.version}… {done / 1048576:.1f} Mo")
        part.replace(dest)
    except urllib.error.HTTPError as exc:
        part.unlink(missing_ok=True)
        raise UpdateError(f"Téléchargement du paquet RPM refusé (HTTP {exc.code}).") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        part.unlink(missing_ok=True)
        raise UpdateError(f"Échec du téléchargement du paquet RPM : {exc}") from exc
    report(1.0, "Paquet RPM téléchargé")
    return dest


def rpm_install_command(
    rpm_path: Path | str, prefix: Sequence[str] | None = None, immutable: bool | None = None
) -> list[str]:
    """Commande d'installation du paquet RPM (dnf classique, ou rpm-ostree sur système immuable)."""
    from .dependencies import is_immutable_system, privilege_prefix

    if prefix is None:
        prefix = privilege_prefix()
    if immutable is None:
        immutable = is_immutable_system()
    if immutable:
        return [*prefix, "rpm-ostree", "install", "--idempotent", "--allow-inactive", str(rpm_path)]
    return [*prefix, "dnf", "install", "-y", str(rpm_path)]


def install_rpm_update(
    rpm_path: Path,
    progress: Progress | None = None,
    runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
    prefix: Sequence[str] | None = None,
    immutable: bool | None = None,
) -> str:
    """Installe le paquet RPM de mise à jour sur le système.

    Retourne "installed" (dnf : relance de l'application possible) ou "reboot"
    (rpm-ostree sur Silverblue/Kinoite : un redémarrage du système est nécessaire).
    """
    report = progress or (lambda _f, _m: None)
    rpm_path = Path(rpm_path)
    if not rpm_path.is_file():
        raise UpdateError("Paquet RPM de mise à jour introuvable.")
    if immutable is None:
        from .dependencies import is_immutable_system

        immutable = is_immutable_system()
    command = rpm_install_command(rpm_path, prefix=prefix, immutable=immutable)
    report(0.0, "Installation du paquet RPM (autorisation requise)…")
    try:
        result = runner(command, check=False)
    except OSError as exc:
        raise UpdateError(f"Impossible de lancer l'installation du paquet RPM : {exc}") from exc
    if result.returncode != 0:
        raise UpdateError(
            "L'installation du paquet RPM a échoué (mot de passe refusé ou dnf indisponible). "
            "Installez-le manuellement : sudo dnf install " + str(rpm_path)
        )
    report(1.0, "Paquet RPM installé")
    return "reboot" if immutable else "installed"


def _validate_archive(archive: Path) -> None:
    try:
        with zipfile.ZipFile(archive) as zf:
            names = set(zf.namelist())
            # Les archives d'étiquette / de branche GitHub placent tout dans un dossier racine.
            first_parts = {name.split("/", 1)[0] for name in names if "/" in name}
            if len(first_parts) == 1 and all("/" in name for name in names if name.strip("/")):
                prefix = next(iter(first_parts)) + "/"
                names = {name[len(prefix):] if name.startswith(prefix) else "" for name in names}
            for member in REQUIRED_MEMBERS:
                if member not in names:
                    raise UpdateError(f"Archive de mise à jour incomplète : {member} manquant.")
            for name in names:
                if name.startswith("/") or ".." in Path(name).parts:
                    raise UpdateError("Archive de mise à jour dangereuse.")
    except zipfile.BadZipFile as exc:
        raise UpdateError("L'archive de mise à jour est corrompue.") from exc


def default_install_root() -> Path:
    data = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return data / APP_STATE_DIR_NAME / "app"


def current_app_root() -> Path | None:
    """Dossier de l'application en cours d'exécution (contient src/, data/, bin/)."""
    package_dir = Path(__file__).resolve().parent
    root = package_dir.parent.parent
    if (root / "src" / "fedora_theme_studio").is_dir() and (root / "bin" / "fedora-theme-studio").is_file():
        return root
    return None


def uninstall_targets(
    *,
    home: Path | None = None,
    data_home: Path | None = None,
    config_home: Path | None = None,
    cache_home: Path | None = None,
    remove_config: bool = False,
) -> list[Path]:
    """Liste les fichiers et dossiers créés par l'installation de l'application.

    Les thèmes, icônes, curseurs, fonds d'écran et extensions installés dans ~/.local/share restent en place.
    """
    home = Path(home) if home is not None else Path.home()
    data = Path(data_home) if data_home is not None else home / ".local" / "share"
    config = Path(config_home) if config_home is not None else home / ".config"
    cache = Path(cache_home) if cache_home is not None else home / ".cache"
    targets: list[Path] = [
        data / APP_STATE_DIR_NAME,
        home / ".local" / "bin" / "fedora-theme-studio",
        data / "applications" / f"{__app_id__}.desktop",
        data / "metainfo" / f"{__app_id__}.metainfo.xml",
        data / "icons" / "hicolor" / "scalable" / "apps" / f"{__app_id__}.svg",
        data / "icons" / "hicolor" / "512x512" / "apps" / f"{__app_id__}.png",
        data / "icons" / "hicolor" / "256x256" / "apps" / f"{__app_id__}.png",
        cache / APP_STATE_DIR_NAME,
    ]
    if remove_config:
        targets.append(config / APP_STATE_DIR_NAME)
    return targets


def uninstall_application(
    *,
    remove_config: bool = False,
    home: Path | None = None,
    data_home: Path | None = None,
    config_home: Path | None = None,
    cache_home: Path | None = None,
    defer: bool = True,
) -> list[str]:
    """Désinstalle proprement l'application (lanceur, menu, icône, métadonnées, dossier, cache).

    Si l'application tourne depuis son dossier installé, la suppression de ce dossier est différée après la fermeture.
    """
    import shlex

    explicit_home = home is not None
    home = Path(home) if home is not None else Path.home()
    data = (
        Path(data_home)
        if data_home is not None
        else (home / ".local" / "share" if explicit_home else Path(os.environ.get("XDG_DATA_HOME", home / ".local" / "share")))
    )
    installed_root = data / APP_STATE_DIR_NAME
    running_root = current_app_root()
    defer_root = bool(defer and running_root is not None and running_root.resolve() == installed_root.resolve())
    removed: list[str] = []
    for target in uninstall_targets(
        home=home, data_home=data, config_home=config_home, cache_home=cache_home, remove_config=remove_config
    ):
        target = Path(target)
        try:
            if not target.exists() and not target.is_symlink():
                continue
            if defer_root and (target == installed_root or installed_root in target.parents):
                continue
            if target.is_dir() and not target.is_symlink():
                shutil.rmtree(target)
            else:
                target.unlink()
            removed.append(str(target))
        except OSError:
            continue
    if defer_root and installed_root.exists():
        try:
            subprocess.Popen(
                ["sh", "-c", f"sleep 1; rm -rf -- {shlex.quote(str(installed_root))}"],
                start_new_session=True,
            )
            removed.append(str(installed_root))
        except OSError:
            pass
    for tool, args in (
        ("update-desktop-database", [str(data / "applications")]),
        ("gtk-update-icon-cache", ["-f", "-t", str(data / "icons" / "hicolor")]),
    ):
        exe = shutil.which(tool)
        if exe and Path(args[-1]).exists():
            try:
                subprocess.run([exe, *args], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15, check=False)
            except (OSError, subprocess.SubprocessError):
                pass
    return removed


def apply_update(archive: Path, install_root: Path, progress: Progress | None = None) -> Path:
    """Remplace le dossier de l'application par la nouvelle version (échange atomique)."""
    report = progress or (lambda _f, _m: None)
    _validate_archive(archive)
    install_root = Path(install_root).expanduser()
    install_root.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix="app-new-", dir=str(install_root.parent)))
    backup = install_root.with_name(install_root.name + ".old")
    try:
        report(0.1, "Extraction de la mise à jour…")
        with zipfile.ZipFile(archive) as zf:
            zf.extractall(staging)
        # Certaines archives placent tout dans un dossier racine.
        source = staging
        entries = [p for p in staging.iterdir()]
        if len(entries) == 1 and entries[0].is_dir() and (entries[0] / "src").is_dir():
            source = entries[0]
        for member in REQUIRED_MEMBERS:
            if not (source / member).is_file():
                raise UpdateError(f"Archive de mise à jour incomplète : {member} manquant.")
        launcher = source / "bin" / "fedora-theme-studio"
        launcher.chmod(launcher.stat().st_mode | 0o755)
        report(0.7, "Installation de la nouvelle version…")
        if backup.exists():
            shutil.rmtree(backup, ignore_errors=True)
        if install_root.exists():
            install_root.rename(backup)
        try:
            source.rename(install_root)
        except OSError:
            if backup.exists() and not install_root.exists():
                backup.rename(install_root)
            raise
        report(0.9, "Nettoyage…")
        shutil.rmtree(backup, ignore_errors=True)
        report(1.0, "Mise à jour installée")
        return install_root
    except OSError as exc:
        raise UpdateError(f"Impossible de remplacer l'application : {exc}") from exc
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def restart_app(app_root: Path | None = None) -> None:
    """Relance l'application sur la nouvelle version (os.execv)."""
    root = Path(app_root) if app_root else default_install_root()
    env = os.environ.copy()
    src = root / "src"
    if src.is_dir():
        env["PYTHONPATH"] = str(src) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
        env["FTS_APP_ROOT"] = str(root)
        os.chdir(str(root))
        python = sys.executable or "python3"
        os.execve(python, [python, "-m", "fedora_theme_studio"] + sys.argv[1:], env)
    launcher = root / "bin" / "fedora-theme-studio"
    if launcher.is_file():
        os.execve(str(launcher), [str(launcher)] + sys.argv[1:], env)
    raise UpdateError("Impossible de relancer l'application : lanceur introuvable.")


def changelog_path() -> Path | None:
    """Cherche CHANGELOG.md dans le dossier de l'application."""
    candidates: list[Path] = []
    env_root = os.environ.get("FTS_APP_ROOT")
    if env_root:
        candidates.append(Path(env_root) / "CHANGELOG.md")
    root = current_app_root()
    if root:
        candidates.append(root / "CHANGELOG.md")
    candidates.append(Path.cwd() / "CHANGELOG.md")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def read_changelog() -> str:
    path = changelog_path()
    if path is None:
        return "Changelog indisponible. Consultez https://github.com/" + GITHUB_REPO + "/blob/main/CHANGELOG.md"
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "Impossible de lire le changelog."
