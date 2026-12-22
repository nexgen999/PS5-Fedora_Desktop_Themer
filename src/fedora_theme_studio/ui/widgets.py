"""Widgets réutilisables : images distantes, galerie d'aperçus, aide asynchrone."""

from __future__ import annotations

import hashlib
import html
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gio, GLib, Gtk, Pango  # noqa: E402

from ..config import AppPaths  # noqa: E402

_IMAGE_POOL = ThreadPoolExecutor(max_workers=6, thread_name_prefix="fts-image")
_IMAGE_LOCK = threading.Lock()
_IMAGE_PENDING: dict[str, list[Callable[[str | None], None]]] = {}


def run_async(
    func: Callable[[], Any],
    on_done: Callable[[Any], None] | None = None,
    on_error: Callable[[Exception], None] | None = None,
) -> None:
    """Exécute func dans un thread et rappelle le résultat sur le thread GTK."""

    def worker() -> None:
        try:
            result = func()
        except Exception as exc:  # noqa: BLE001 - remonté à l'interface
            error = exc

            def report_error(err: Exception = error) -> bool:
                if on_error is not None:
                    on_error(err)
                return False

            GLib.idle_add(report_error)
        else:
            value = result

            def report_done(res: Any = value) -> bool:
                if on_done is not None:
                    on_done(res)
                return False

            GLib.idle_add(report_done)

    threading.Thread(target=worker, daemon=True).start()


class _HtmlText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in {"script", "style"}:
            self._skip += 1
        elif tag in {"br", "p", "div", "li", "h1", "h2", "h3", "h4", "tr"}:
            self.parts.append("\n")
        elif tag == "li":
            self.parts.append("• ")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style"} and self._skip:
            self._skip -= 1
        elif tag in {"p", "div", "ul", "ol", "h1", "h2", "h3", "h4"}:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)

    def text(self) -> str:
        return "".join(self.parts)


def html_to_text(raw: str) -> str:
    """Convertit la description HTML de gnome-look.org en texte lisible."""
    parser = _HtmlText()
    try:
        parser.feed(str(raw or ""))
        text = parser.text()
    except Exception:  # noqa: BLE001
        text = str(raw or "")
    text = html.unescape(text)
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    cleaned: list[str] = []
    for line in lines:
        if line or (cleaned and cleaned[-1]):
            cleaned.append(line)
    return "\n".join(cleaned).strip() or "Aucune description fournie."


def preview_cache_path(paths: AppPaths, url: str) -> Path:
    suffix = Path(url.split("?", 1)[0]).suffix.lower()
    if suffix not in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".avif", ".bmp"}:
        suffix = ".img"
    digest = hashlib.sha1(url.encode("utf-8")).hexdigest()
    return paths.preview_cache / f"{digest}{suffix}"


def cached_preview(paths: AppPaths, url: str) -> Path | None:
    """Chemin local si l'image est déjà en cache (sinon None)."""
    if not url:
        return None
    candidate = preview_cache_path(paths, url)
    return candidate if candidate.is_file() and candidate.stat().st_size > 0 else None


def fetch_preview(paths: AppPaths, url: str, callback: Callable[[str | None], None]) -> None:
    """Télécharge une image d'aperçu en cache puis appelle callback(chemin local)."""
    if not url:
        callback(None)
        return
    local = preview_cache_path(paths, url)
    if local.is_file() and local.stat().st_size > 0:
        callback(str(local))
        return
    with _IMAGE_LOCK:
        pending = _IMAGE_PENDING.get(url)
        if pending is not None:
            pending.append(callback)
            return
        _IMAGE_PENDING[url] = [callback]

    def work() -> None:
        import urllib.request

        from ..config import USER_AGENT

        result: str | None = None
        try:
            local.parent.mkdir(parents=True, exist_ok=True)
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "image/*,*/*"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = resp.read()
            if data:
                tmp = local.with_name(local.name + ".part")
                tmp.write_bytes(data)
                tmp.replace(local)
                result = str(local)
        except Exception:  # noqa: BLE001 - aperçu facultatif
            result = None

        def finish() -> bool:
            with _IMAGE_LOCK:
                callbacks = _IMAGE_PENDING.pop(url, [])
            for cb in callbacks:
                try:
                    cb(result)
                except Exception:  # noqa: BLE001
                    pass
            return False

        GLib.idle_add(finish)

    _IMAGE_POOL.submit(work)


def set_picture_file(picture: Gtk.Picture, path: str | None) -> bool:
    if not path:
        return False
    try:
        picture.set_filename(path)
        return True
    except GLib.Error:
        return False


class RemotePicture(Gtk.Picture):
    """Gtk.Picture qui charge une image distante via le cache local."""

    def __init__(self, paths: AppPaths, url: str, width: int = 250, height: int = 140) -> None:
        super().__init__()
        self._paths = paths
        self.set_content_fit(Gtk.ContentFit.COVER)
        self.set_can_shrink(True)
        self.set_size_request(width, height)
        self.set_hexpand(True)
        self.add_css_class("preview-picture")
        self._alive = True
        self.connect("destroy", self._on_destroy)
        local = cached_preview(paths, url)
        if local is not None:
            set_picture_file(self, str(local))
        else:
            fetch_preview(paths, url, self._on_loaded)

    def _on_destroy(self, *_args) -> None:
        self._alive = False

    def _on_loaded(self, path: str | None) -> None:
        if path and self._alive:
            set_picture_file(self, path)


class PreviewGallery(Gtk.Box):
    """Aperçu principal + vignettes cliquables."""

    def __init__(self, paths: AppPaths, urls: list[str]) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self._paths = paths
        self._urls = urls
        self._alive = True
        self.connect("destroy", lambda *_: setattr(self, "_alive", False))

        self.main = Gtk.Picture()
        self.main.set_content_fit(Gtk.ContentFit.CONTAIN)
        self.main.set_can_shrink(True)
        self.main.set_size_request(-1, 280)
        self.main.add_css_class("preview-main")
        self.append(self.main)

        if len(urls) > 1:
            thumbs = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            thumbs.add_css_class("preview-thumbs")
            self._buttons: list[Gtk.Button] = []
            for index, url in enumerate(urls[:8]):
                button = Gtk.Button()
                button.add_css_class("flat")
                button.add_css_class("thumb-button")
                button.set_tooltip_text(f"Aperçu {index + 1}")
                picture = RemotePicture(paths, url, width=92, height=60)
                picture.set_hexpand(False)
                button.set_child(picture)
                button.connect("clicked", self._on_thumb, index)
                thumbs.append(button)
                self._buttons.append(button)
            scroller = Gtk.ScrolledWindow()
            scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
            scroller.set_child(thumbs)
            self.append(scroller)

        if urls:
            self._show(0)
        else:
            placeholder = Gtk.Label(label="Aucun aperçu disponible")
            placeholder.add_css_class("dim-label")
            self.main.set_alternative_text("Aucun aperçu disponible")
            self.append(placeholder)

    def _on_thumb(self, _button, index: int) -> None:
        self._show(index)

    def _show(self, index: int) -> None:
        if not self._urls or index >= len(self._urls):
            return
        url = self._urls[index]
        local = cached_preview(self._paths, url)
        if local is not None:
            set_picture_file(self.main, str(local))
            return
        fetch_preview(self._paths, url, self._apply_main)

    def _apply_main(self, path: str | None) -> None:
        if path and self._alive:
            set_picture_file(self.main, path)


def make_label(
    text: str = "",
    *,
    css: tuple[str, ...] = (),
    wrap: bool = False,
    xalign: float = 0.0,
    selectable: bool = False,
    ellipsize: str | None = None,
    justify: str | None = None,
) -> Gtk.Label:
    label = Gtk.Label(label=text)
    label.set_xalign(xalign)
    if justify == "center":
        label.set_justify(Gtk.Justification.CENTER)
    if wrap:
        label.set_wrap(True)
        label.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
    if selectable:
        label.set_selectable(True)
    if ellipsize == "end":
        label.set_ellipsize(Pango.EllipsizeMode.END)
    for name in css:
        label.add_css_class(name)
    return label


def make_button(label: str, icon: str | None = None, *, css: tuple[str, ...] = ()) -> Gtk.Button:
    button = Gtk.Button()
    content = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    content.set_halign(Gtk.Align.CENTER)
    if icon:
        image = Gtk.Image.new_from_icon_name(icon)
        content.append(image)
    text_label = Gtk.Label(label=label)
    if label:
        content.append(text_label)
    button.set_child(content)
    button.set_tooltip_text(label or icon or "")
    button.label_widget = text_label  # type: ignore[attr-defined]
    for name in css:
        button.add_css_class(name)
    return button


def set_button_label(button: Gtk.Button, text: str) -> None:
    label = getattr(button, "label_widget", None)
    if label is not None:
        label.set_text(text)
    else:
        button.set_tooltip_text(text)


def changelog_to_about_markup(markdown: str) -> str:
    """Convertit le changelog Markdown au format attendu par Adw.AboutDialog.

    Adw.AboutDialog (libadwaita 1.5) accepte un sous-ensemble XML : <p>, <ul>, <li>.
    """
    blocks = parse_changelog_blocks(markdown)
    parts: list[str] = []
    items: list[str] = []
    index = 0

    def flush_items() -> None:
        if items:
            parts.append("<ul>" + "".join(f"<li>{item}</li>" for item in items) + "</ul>")
            items.clear()

    while index < len(blocks):
        kind, text = blocks[index]
        safe = GLib.markup_escape_text(text)
        if kind == "item":
            items.append(safe)
        elif kind == "version":
            flush_items()
            line = safe
            if index + 1 < len(blocks) and blocks[index + 1][0] == "date":
                line += " — " + GLib.markup_escape_text(blocks[index + 1][1])
                index += 1
            parts.append(f"<p>{line}</p>")
        else:
            flush_items()
            parts.append(f"<p>{safe}</p>")
        index += 1
    flush_items()
    return "".join(parts) if parts else "<p>Version initiale.</p>"


def parse_changelog_blocks(markdown: str) -> list[tuple[str, str]]:
    """Transforme CHANGELOG.md en blocs (type, texte) : 'version', 'date', 'item', 'section', 'text'."""
    blocks: list[tuple[str, str]] = []
    for raw in markdown.splitlines():
        line = raw.rstrip()
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("# "):
            continue
        if stripped.startswith("## "):
            heading = stripped[3:].strip()
            match = re.match(r"\[?([^\]]+?)\]?\s*(?:-\s*(.+))?$", heading)
            version = match.group(1).strip() if match else heading
            date = (match.group(2) or "").strip() if match else ""
            blocks.append(("version", f"Version {version}"))
            if date:
                blocks.append(("date", date))
            continue
        if stripped.startswith("### "):
            blocks.append(("section", stripped[4:].strip()))
            continue
        if stripped.startswith(("- ", "* ")):
            blocks.append(("item", stripped[2:].strip().replace("`", "")))
            continue
        blocks.append(("text", stripped.replace("`", "")))
    # Retire le préambule avant la première version (texte libre non structuré).
    for index, (kind, _text) in enumerate(blocks):
        if kind == "version":
            return blocks[index:]
    return blocks
