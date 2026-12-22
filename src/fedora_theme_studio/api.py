"""Client de l'API OCS d'OpenDesktop / gnome-look.org."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

from .config import API_BASE, USER_AGENT, WEBSITE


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


def download_file(
    url: str,
    dest,
    *,
    progress: Callable[[float, str], None] | None = None,
    expected_md5: str = "",
    expected_size_kb: int = 0,
    user_agent: str = USER_AGENT,
    timeout: float = 30.0,
) -> None:
    """Télécharge url vers dest avec barre de progression (0.0 → 1.0)."""
    import hashlib
    from pathlib import Path

    destination = Path(dest)
    destination.parent.mkdir(parents=True, exist_ok=True)
    part = destination.with_name(destination.name + ".part")
    req = urllib.request.Request(
        url,
        headers={"User-Agent": user_agent, "Referer": WEBSITE + "/", "Accept": "*/*"},
    )
    digest = hashlib.md5()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp, part.open("wb") as fh:
            total = _to_int(resp.headers.get("Content-Length"), 0)
            if total <= 0 and expected_size_kb > 0:
                total = expected_size_kb * 1024
            done = 0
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
    except urllib.error.HTTPError as exc:
        raise ApiError(f"Téléchargement refusé par le serveur (HTTP {exc.code}).") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ApiError(f"Échec du téléchargement : {exc}") from exc
    finally:
        if part.exists():
            try:
                part.unlink()
            except OSError:
                pass
    if progress:
        progress(1.0, "Téléchargement terminé")
