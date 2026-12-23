"""Client de l'API OCS d'OpenDesktop / gnome-look.org."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

from .config import API_BASE, EGO_BASE, USER_AGENT, WEBSITE


class ApiError(RuntimeError):
    """Erreur renvoyée par l'API gnome-look.org."""


def _items(payload: dict[str, Any]) -> list[dict[str, Any]]:
    data = payload.get("data")
    if isinstance(data, dict):
        return [data]
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    return []


def _validate_payload(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ApiError("Réponse invalide du serveur.")
    statuscode = payload.get("statuscode")
    status = str(payload.get("status", "")).lower()
    if status != "ok" or statuscode not in (100, "100", None, ""):
        if str(statuscode) == "200":
            raise ApiError("Trop de requêtes envoyées à gnome-look.org. Réessayez dans quelques minutes.")
        message = payload.get("message") or "requête refusée"
        raise ApiError(f"Erreur de l'API gnome-look.org : {message} (code {statuscode}).")
    return payload


class OcsClient:
    def __init__(self, base_url: str = API_BASE, timeout: float = 25.0, user_agent: str = USER_AGENT):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.user_agent = user_agent

    # -- requêtes bas niveau -------------------------------------------------
    def _get_json(self, path: str, params: dict[str, Any] | None = None, retries: int = 2) -> dict[str, Any]:
        query = {"format": "json"}
        if params:
            query.update({k: v for k, v in params.items() if v not in (None, "")})
        url = f"{self.base_url}/{path.lstrip('/')}?{urllib.parse.urlencode(query)}"
        last_error: Exception | None = None
        for attempt in range(retries + 1):
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": self.user_agent,
                    "Accept": "application/json",
                    "Referer": WEBSITE + "/",
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    payload = json.loads(resp.read().decode("utf-8", errors="replace"))
                break
            except urllib.error.HTTPError as exc:
                if exc.code in (429, 500, 502, 503, 504) and attempt < retries:
                    time.sleep(1.5 * (attempt + 1))
                    last_error = exc
                    continue
                raise ApiError(f"Le serveur a répondu avec le code HTTP {exc.code}.") from exc
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                if attempt < retries:
                    time.sleep(1.0 * (attempt + 1))
                    last_error = exc
                    continue
                raise ApiError(f"Impossible de joindre gnome-look.org : {exc}") from exc
            except ValueError as exc:
                raise ApiError("Réponse invalide du serveur (JSON illisible).") from exc
        else:  # pragma: no cover - boucle toujours interrompue
            raise ApiError(f"Échec de la requête : {last_error}")

        return _validate_payload(payload)

    # -- API publique --------------------------------------------------------
    def categories(self) -> list[dict[str, Any]]:
        return _items(self._get_json("content/categories"))

    def list_content(
        self,
        category_ids: tuple[int, ...] | list[int],
        *,
        search: str = "",
        sortmode: str = "down",
        page: int = 0,
        pagesize: int = 24,
    ) -> tuple[list[dict[str, Any]], int]:
        """Retourne (éléments, nombre total) pour les catégories demandées."""
        cats = "x".join(str(int(c)) for c in category_ids)
        payload = self._get_json(
            "content/data",
            {
                "categories": cats,
                "search": search.strip(),
                "sortmode": sortmode,
                "page": page,
                "pagesize": pagesize,
            },
        )
        total = payload.get("totalitems")
        try:
            total_int = int(total)
        except (TypeError, ValueError):
            total_int = len(_items(payload))
        return _items(payload), total_int

    def content(self, content_id: int | str) -> dict[str, Any]:
        """Détails complets d'un élément."""
        payload = self._get_json(f"content/data/{int(content_id)}")
        items = _items(payload)
        if not items:
            raise ApiError("Élément introuvable sur gnome-look.org.")
        return items[0]

    def get_json(self, url: str, timeout: float | None = None) -> Any:
        req = urllib.request.Request(url, headers={"User-Agent": self.user_agent, "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout or self.timeout) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))


# -- helpers purs ------------------------------------------------------------
def item_downloads(item: dict[str, Any]) -> list[dict[str, Any]]:
    """Liste des fichiers téléchargeables d'un élément (downloadlink1..N)."""
    out: list[dict[str, Any]] = []
    i = 1
    while i <= 20:
        url = item.get(f"downloadlink{i}")
        if not url:
            break
        price = str(item.get(f"downloadprice{i}") or "0")
        out.append(
            {
                "url": str(url),
                "name": str(item.get(f"downloadname{i}") or f"fichier-{i}"),
                "size_kb": _to_int(item.get(f"downloadsize{i}")),
                "md5": str(item.get(f"downloadmd5sum{i}") or "").strip().lower(),
                "version": str(item.get(f"download_version{i}") or item.get("version") or ""),
                "price": price,
            }
        )
        i += 1
    return out


def item_previews(item: dict[str, Any]) -> list[str]:
    urls: list[str] = []
    for i in range(1, 15):
        url = item.get(f"previewpic{i}")
        if url and url not in urls:
            urls.append(str(url))
    return urls


def item_summary(item: dict[str, Any]) -> str:
    text = str(item.get("summary") or "").strip()
    if not text or text.lower() == str(item.get("name") or "").strip().lower():
        text = ""
    return text


def _to_int(value: Any, default: int = 0) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def item_id(item: dict[str, Any]) -> int:
    return _to_int(item.get("id"))


def format_downloads(count: Any) -> str:
    n = _to_int(count)
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f} M"
    if n >= 1_000:
        return f"{n / 1_000:.1f} k"
    return str(n)


def format_size(kb: Any) -> str:
    n = _to_int(kb)
    if n <= 0:
        return "taille inconnue"
    if n >= 1024 * 1024:
        return f"{n / 1024 / 1024:.1f} Go"
    if n >= 1024:
        return f"{n / 1024:.1f} Mo"
    return f"{n} Ko"


def version_newer(candidate: str, local: str) -> bool:
    """Compare deux versions type « 1.2.3 » (vrai si candidate est plus récente que local)."""
    import re

    def parse(value: str) -> tuple[int, ...]:
        match = re.search(r"(\d+)(?:\.(\d+))?(?:\.(\d+))?", str(value or ""))
        if not match:
            return (0,)
        return tuple(int(p) if p is not None else 0 for p in match.groups())

    a, b = parse(candidate), parse(local)
    length = max(len(a), len(b))
    a += (0,) * (length - len(a))
    b += (0,) * (length - len(b))
    return a > b


def download_file(
    url: str,
    dest,
    *,
    progress: Callable[[float, str], None] | None = None,
    expected_md5: str = "",
    expected_size_kb: int = 0,
    user_agent: str = USER_AGENT,
    timeout: float = 30.0,
    resume: bool = True,
) -> None:
    """Télécharge url vers dest avec barre de progression (0.0 → 1.0).

    Si un fichier .part existe (téléchargement interrompu), la reprise reprend les octets déjà reçus
    avec l'en-tête HTTP Range. Si le serveur ignore la plage, le téléchargement repart de zéro.
    """
    import hashlib
    from pathlib import Path

    destination = Path(dest)
    destination.parent.mkdir(parents=True, exist_ok=True)
    part = destination.with_name(destination.name + ".part")
    existing = 0
    digest = hashlib.md5()
    if resume and part.is_file():
        try:
            existing = part.stat().st_size
            if existing > 0:
                with part.open("rb") as fh:
                    while True:
                        block = fh.read(1048576)
                        if not block:
                            break
                        digest.update(block)
        except OSError:
            existing = 0
            digest = hashlib.md5()
    headers = {"User-Agent": user_agent, "Referer": WEBSITE + "/", "Accept": "*/*"}
    if existing > 0:
        headers["Range"] = f"bytes={existing}-"
    req = urllib.request.Request(url, headers=headers)
    completed = False
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200) or 200
            length = _to_int(resp.headers.get("Content-Length"), 0)
            if existing > 0 and status == 206:
                # Le serveur accepte la reprise : on ajoute les octets restants.
                total = existing + length if length > 0 else 0
                mode = "ab"
            else:
                # Réponse complète (200) ou reprise impossible : on repart de zéro.
                existing = 0
                digest = hashlib.md5()
                total = length
                mode = "wb"
            if total <= 0 and expected_size_kb > 0:
                total = expected_size_kb * 1024
            with part.open(mode) as fh:
                done = existing
                last_report = 0.0
                while True:
                    chunk = resp.read(262144)
                    if not chunk:
                        break
                    fh.write(chunk)
                    digest.update(chunk)
                    done += len(chunk)
                    now = time.monotonic()
                    if progress and (now - last_report >= 0.15 or (total and done >= total)):
                        last_report = now
                        fraction = (done / total) if total > 0 else -1.0
                        progress(min(fraction, 1.0) if total else -1.0, f"Téléchargement… {done / 1048576:.1f} Mo")
        if expected_md5 and digest.hexdigest() != expected_md5:
            raise ApiError("Le fichier téléchargé est corrompu (somme MD5 différente).")
        part.replace(destination)
        completed = True
    except urllib.error.HTTPError as exc:
        if exc.code == 416 and existing > 0:
            # Le fichier .part est déjà complet (ou plus long que la ressource distante).
            if expected_md5 and digest.hexdigest() == expected_md5:
                part.replace(destination)
                completed = True
            else:
                try:
                    part.unlink(missing_ok=True)
                except OSError:
                    pass
                return download_file(
                    url,
                    dest,
                    progress=progress,
                    expected_md5=expected_md5,
                    expected_size_kb=expected_size_kb,
                    user_agent=user_agent,
                    timeout=timeout,
                    resume=False,
                )
        else:
            raise ApiError(f"Téléchargement refusé par le serveur (HTTP {exc.code}).") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ApiError(f"Échec du téléchargement : {exc}") from exc
    if not completed:
        if part.exists():
            try:
                part.unlink()
            except OSError:
                pass
        raise ApiError("Téléchargement interrompu.")
    if progress:
        progress(1.0, "Téléchargement terminé")


def detect_gnome_shell_version() -> str:
    """Version majeure de GNOME Shell installée (ex. '49'), ou chaîne vide."""
    import re
    import subprocess

    for cmd in (["gnome-shell", "--version"], ["gsettings", "get", "org.gnome.shell", "shell-version"]):
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=5, check=False)
        except (OSError, subprocess.SubprocessError):
            continue
        text = (result.stdout or "") + " " + (result.stderr or "")
        match = re.search(r"(\d+)\.(\d+)", text)
        if match:
            return match.group(1)
    return ""


class EgoClient:
    """Client de l'API publique de extensions.gnome.org."""

    SORT_MAP = {"down": "downloads", "high": "popularity", "alpha": "name", "new": "downloads"}

    def __init__(self, base_url: str = EGO_BASE, timeout: float = 25.0, user_agent: str = USER_AGENT):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.user_agent = user_agent
        self._shell_version: str | None = None

    def _get_json(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        url = f"{self.base_url}/{path.lstrip('/')}"
        if params:
            url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v not in (None, "")})
        req = urllib.request.Request(
            url,
            headers={"User-Agent": self.user_agent, "Accept": "application/json", "Referer": self.base_url + "/"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise ApiError("Extension introuvable sur extensions.gnome.org.") from exc
            raise ApiError(f"extensions.gnome.org a répondu avec le code HTTP {exc.code}.") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ApiError(f"Impossible de joindre extensions.gnome.org : {exc}") from exc
        except ValueError as exc:
            raise ApiError("Réponse invalide de extensions.gnome.org.") from exc
        if not isinstance(payload, dict):
            raise ApiError("Réponse invalide de extensions.gnome.org.")
        return payload

    def shell_version(self) -> str:
        if self._shell_version is None:
            self._shell_version = detect_gnome_shell_version()
        return self._shell_version

    def _normalize(self, data: dict[str, Any], *, full: bool = False) -> dict[str, Any]:
        uuid = str(data.get("uuid") or "")
        try:
            pk = int(data.get("pk") or 0)
        except (TypeError, ValueError):
            pk = 0
        versions = data.get("shell_version_map") or {}
        latest_version = ""
        download_url = str(data.get("download_url") or "")
        latest_pk = 0
        if isinstance(versions, dict) and versions:
            def sort_key(name: str):
                return [int(p) if p.isdigit() else 0 for p in str(name).replace("beta", "").split(".")]

            try:
                newest = sorted(versions.keys(), key=sort_key)[-1]
            except (TypeError, ValueError):
                newest = ""
            entry = versions.get(newest) if newest else None
            if isinstance(entry, dict):
                latest_version = str(entry.get("version") or "")
                try:
                    latest_pk = int(entry.get("pk") or 0)
                except (TypeError, ValueError):
                    latest_pk = 0
        if not download_url and latest_pk:
            download_url = f"/download-extension/{urllib.parse.quote(uuid)}.shell-extension.zip?version_tag={latest_pk}"
        screenshot = str(data.get("screenshot") or "")
        link = str(data.get("link") or "")
        item: dict[str, Any] = {
            "id": -pk if pk else -abs(hash(uuid)) % 1000000000,
            "name": str(data.get("name") or uuid or "Extension"),
            "typeid": 156,
            "xdg_type": "gnome_shell_extensions",
            "typename": "Extensions GNOME (extensions.gnome.org)",
            "summary": str(data.get("description") or "").strip().splitlines()[0][:160] if data.get("description") else "",
            "description": str(data.get("description") or ""),
            "downloads": data.get("downloads") or 0,
            "personid": str(data.get("creator") or ""),
            "version": latest_version,
            "detailpage": self.base_url + link if link.startswith("/") else (link or f"{self.base_url}/"),
            "_source": "ego",
            "_uuid": uuid,
            "_shell_version": str(data.get("version") or ""),
        }
        if screenshot:
            item["previewpic1"] = self.base_url + screenshot if screenshot.startswith("/") else screenshot
        if full and download_url:
            if download_url.startswith("/"):
                download_url = self.base_url + download_url
            item["downloadlink1"] = download_url
            item["downloadname1"] = f"{uuid}.shell-extension.zip"
            item["downloadprice1"] = "0"
            item["download_version1"] = latest_version or latest_pk
            item["downloadsize1"] = str(data.get("size_kb") or "")
        return item

    def list_content(
        self,
        category_ids: tuple[int, ...] | list[int] | None = None,
        *,
        search: str = "",
        sortmode: str = "down",
        page: int = 0,
        pagesize: int = 24,
    ) -> tuple[list[dict[str, Any]], int]:
        params = {
            "page": page + 1,
            "n_per_page": pagesize,
            "sort": self.SORT_MAP.get(sortmode, "downloads"),
        }
        if search.strip():
            params["search"] = search.strip()
        payload = self._get_json("extension-query/", params)
        raw_items = payload.get("extensions") or []
        items = [self._normalize(e) for e in raw_items if isinstance(e, dict) and e.get("uuid")]
        try:
            pages = max(1, int(payload.get("numpages") or 1))
            total = pages * pagesize
        except (TypeError, ValueError):
            total = len(items)
        if page + 1 >= pages:
            total = page * pagesize + len(items)
        return items, total

    def content(self, content_id: int | str) -> dict[str, Any]:
        """Détails complets d'une extension (content_id = uuid ou id négatif si uuid connu)."""
        uuid = str(content_id)
        params: dict[str, Any] = {"uuid": uuid}
        shell_version = self.shell_version()
        if shell_version:
            params["shell_version"] = shell_version
        try:
            data = self._get_json("extension-info/", params)
        except ApiError:
            if not shell_version:
                raise
            data = self._get_json("extension-info/", {"uuid": uuid})
        item = self._normalize(data, full=True)
        if not item.get("downloadlink1"):
            raise ApiError("Aucun fichier téléchargeable pour cette extension.")
        return item
