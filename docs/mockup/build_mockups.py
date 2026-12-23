"""Génère les maquettes HTML (captures d'écran du README) à partir de l'API gnome-look.org.

Usage : python3 docs/mockup/build_mockups.py [dossier_sortie]
"""
import html
import json
import pathlib
import shutil
import sys
import urllib.request

OUT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/mockup")
OUT.mkdir(parents=True, exist_ok=True)
ROOT = pathlib.Path(__file__).resolve().parents[2]

CATS = {135: "GTK", 134: "Shell", 132: "Icons", 107: "Cursors", 300: "Wallpapers", 156: "Extensions"}
CACHE = pathlib.Path("/tmp/mock_items.json")


def load_items() -> dict:
    if CACHE.is_file():
        return json.loads(CACHE.read_text())
    out = {}
    for cid, label in CATS.items():
        url = f"https://api.gnome-look.org/ocs/v1/content/data?format=json&categories={cid}&pagesize=8&sortmode=down"
        req = urllib.request.Request(
            url, headers={"User-Agent": "FedoraThemeStudio/0.2 (+https://github.com/nexgen999/PS5-Fedora_Desktop_Themer)"}
        )
        d = json.loads(urllib.request.urlopen(req, timeout=25).read())
        items = []
        for it in d["data"]:
            if it.get("previewpic1"):
                items.append(
                    {
                        "id": it["id"],
                        "name": it["name"],
                        "kind": label,
                        "downloads": it.get("downloads"),
                        "summary": (it.get("summary") or "")[:110],
                        "preview": it["previewpic1"],
                        "size": it.get("downloadsize1"),
                        "author": it.get("personid"),
                        "typename": it.get("typename"),
                        "description": (it.get("description") or "")[:400],
                        "version": it.get("version"),
                        "changed": str(it.get("changed") or "")[:10],
                    }
                )
        out[str(cid)] = items[:8]
    CACHE.write_text(json.dumps(out))
    return out


data = load_items()
gtk, shell, icons, cursors, walls, exts = (data[k] for k in ("135", "134", "132", "107", "300", "156"))
E = html.escape

icon_src = ROOT / "data" / "io.github.nexgen999.FedoraThemeStudio.png"
if icon_src.is_file():
    shutil.copyfile(icon_src, OUT / "app-icon.png")


def fmt_dl(v):
    n = int(v or 0)
    return f"{n/1_000_000:.1f} M" if n >= 1_000_000 else (f"{n/1000:.1f} k" if n >= 1000 else str(n))


CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }
html, body { width: 100%; height: 100%; overflow: hidden; }
body { font-family: 'Cantarell','Inter','Noto Sans','DejaVu Sans',sans-serif; background: #f6f5f4; color: #1e1e1e; font-size: 14px; }
.window { width: 100vw; height: 100vh; display: flex; flex-direction: column; background: #fafafa; }
.headerbar { height: 50px; flex: 0 0 50px; display: flex; align-items: center; padding: 0 12px; gap: 10px;
  background: linear-gradient(#ffffff, #f3f2f1); border-bottom: 1px solid #deddda; }
.sidebar { overflow: hidden; width: 236px; flex: 0 0 236px; }
.side-item { padding: 8px 10px; gap: 8px; font-size: 13px; line-height: 1.2; }
.config-pane { overflow-y: auto; }
.hb-btn { width: 34px; height: 34px; border-radius: 9px; display: flex; align-items: center; justify-content: center; color: #444; font-size: 17px; }
.switcher { margin: 0 auto; background: #e8e7e6; border-radius: 10px; padding: 3px; display: flex; gap: 2px; }
.switcher .seg { padding: 6px 14px; border-radius: 8px; color: #555; display: flex; gap: 7px; align-items: center; font-weight: 600; font-size: 13.5px; }
.switcher .seg.active { background: #ffffff; color: #1e1e1e; box-shadow: 0 1px 3px rgba(0,0,0,.16); }
.version { color: #6d6d6d; font-size: 12.5px; font-weight: 600; margin-right: 6px; }
.content { flex: 1 1 auto; overflow: hidden; display: flex; flex-direction: column; min-height: 0; }
.controls { display: flex; gap: 8px; padding: 12px 14px 8px 14px; align-items: center; }
.dropdown, .refresh { height: 36px; background: #ffffff; border: 1px solid #d6d5d3; border-radius: 9px; padding: 0 12px; display: flex; align-items: center; gap: 10px; font-weight: 600; font-size: 13px; color: #2b2b2b; }
.dropdown .chev { color: #888; font-size: 11px; }
.search { flex: 1; height: 36px; background: #ffffff; border: 1px solid #d6d5d3; border-radius: 9px; display: flex; align-items: center; gap: 8px; padding: 0 12px; color: #6f6f6f; }
.info { padding: 2px 18px 10px 18px; color: #7c7c7c; font-size: 12px; }
.grid { padding: 0 14px 14px 14px; display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; flex: 1; align-content: start; overflow: hidden; }
.card { background: #ffffff; border: 1px solid #e2e1df; border-radius: 12px; overflow: hidden; display: flex; flex-direction: column; box-shadow: 0 1px 2px rgba(0,0,0,.04); }
.card .thumb { aspect-ratio: 16 / 9; width: 100%; object-fit: cover; background: #ecebea; display: block; }
.card .body { padding: 9px 12px 11px 12px; display: flex; flex-direction: column; gap: 3px; }
.card .title-row { display: flex; align-items: center; gap: 6px; }
.card .name { font-weight: 700; font-size: 14px; flex: 1; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.badge { background: #e2f4e8; color: #1b7a3d; border-radius: 99px; padding: 1px 8px; font-size: 11px; font-weight: 700; }
.badge.blue { background: #e3eefb; color: #1a5fb4; }
.card .meta { color: #7b7b7b; font-size: 12px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.card .summary { color: #8b8b8b; font-size: 11.5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.overlay { position: fixed; inset: 0; background: rgba(20,20,24,.42); display: flex; align-items: center; justify-content: center; }
.dialog { width: 760px; max-height: 90vh; background: #fafafa; border-radius: 16px; overflow: hidden; box-shadow: 0 18px 60px rgba(0,0,0,.35); display: flex; flex-direction: column; border: 1px solid rgba(0,0,0,.12); }
.dialog .headerbar { flex: 0 0 48px; height: 48px; }
.dialog .dtitle { margin: 0 auto; text-align: center; line-height: 1.15; }
.dialog .dtitle small { display: block; color: #777; font-weight: 400; font-size: 11.5px; }
.dialog .dbody { padding: 12px 20px 16px 20px; overflow: hidden; display: flex; flex-direction: column; gap: 9px; }
.gallery-main { width: 100%; height: 240px; border-radius: 12px; object-fit: cover; background: #e9e8e7; display: block; }
.thumbs { display: flex; gap: 6px; margin-top: 6px; }
.thumbs img { width: 88px; height: 52px; object-fit: cover; border-radius: 8px; border: 2px solid transparent; background: #e9e8e7; }
.thumbs img.sel { border-color: #3584e4; }
.dmeta { color: #7b7b7b; font-size: 12px; }
.dheading { font-weight: 700; font-size: 14px; margin-top: 1px; }
.ddesc { font-size: 12.5px; line-height: 1.42; color: #333; background: #ffffff; border: 1px solid #e2e1df; border-radius: 10px; padding: 9px 12px; }
.tabs { display: flex; gap: 4px; border-bottom: 1px solid #deddda; margin-top: 1px; }
.tab { padding: 7px 14px; font-weight: 600; font-size: 13px; color: #666; border-bottom: 2px solid transparent; margin-bottom: -1px; }
.tab.active { color: #1c71d8; border-bottom-color: #1c71d8; }
.progbox { background: #eef5fd; border: 1px solid #cfe0f4; border-radius: 10px; padding: 8px 11px; display: flex; flex-direction: column; gap: 6px; }
.progtext { display: flex; justify-content: space-between; font-size: 12px; color: #23538f; }
.progress-lg { height: 8px; border-radius: 99px; background: #d3e3f5; overflow: hidden; }
.progress-lg > div { height: 100%; width: 68%; background: #3584e4; border-radius: 99px; }
.actions { display: flex; align-items: center; gap: 10px; margin-top: 1px; }
.btn { height: 36px; border-radius: 99px; padding: 0 17px; display: inline-flex; align-items: center; gap: 7px; font-weight: 700; font-size: 13px; border: none; }
.btn.primary { background: #3584e4; color: #fff; box-shadow: 0 1px 2px rgba(0,0,0,.15); }
.btn.destructive { background: #fdeaea; color: #c01c28; border: 1px solid #f4c7ca; }
.btn.ghost { background: #ffffff; color: #2b2b2b; border: 1px solid #d6d5d3; margin-left: auto; }
.btn.small { height: 30px; padding: 0 12px; font-size: 12px; }
.path { color: #7b7b7b; font-size: 12px; font-family: 'DejaVu Sans Mono', monospace; }
.listwrap { padding: 18px 0 10px 0; overflow: hidden; flex: 1; display: flex; flex-direction: column; align-items: center; }
.list { width: 820px; display: flex; flex-direction: column; gap: 13px; }
.sect { font-weight: 700; font-size: 15px; color: #2a2a2a; }
.boxed { background: #ffffff; border: 1px solid #e2e1df; border-radius: 14px; overflow: hidden; box-shadow: 0 1px 2px rgba(0,0,0,.04); }
.row { display: flex; align-items: center; gap: 12px; padding: 9px 14px; border-bottom: 1px solid #efeeec; }
.row:last-child { border-bottom: none; }
.row .ico { width: 30px; height: 30px; border-radius: 8px; background: #eaf2fc; color: #1c71d8; display: flex; align-items: center; justify-content: center; font-size: 15px; flex: 0 0 30px; }
.row .info2 { flex: 1; display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.row .rname { font-weight: 700; font-size: 14px; }
.row .rsub { color: #7b7b7b; font-size: 12px; }
.row .trash { width: 34px; height: 34px; border-radius: 9px; display: flex; align-items: center; justify-content: center; color: #8a2a2a; font-size: 16px; }
.summary-line { color: #7b7b7b; font-size: 12px; padding-top: 2px; }
.tbar { display: flex; align-items: center; gap: 8px; padding: 10px 14px; border-bottom: 1px solid #e7e6e4; }
.tbar .t { font-weight: 700; font-size: 14.5px; }
.tbar .hint { color: #7b7b7b; font-size: 12px; flex: 1; }
.tbar .clr { background: #ffffff; border: 1px solid #d6d5d3; border-radius: 9px; padding: 6px 12px; font-size: 12.5px; font-weight: 600; }
.journal { height: 190px; padding: 10px 14px; background: #f4f3f2; border-bottom: 1px solid #dddcd9; font-family: 'DejaVu Sans Mono','Noto Sans Mono',monospace; font-size: 12.5px; color: #3d3d3d; line-height: 1.6; overflow: hidden; }
.journal .ok { color: #1b7a3d; }
.journal .err { color: #b3261e; }
.term { flex: 1; background: #15171c; color: #e6e6e6; font-family: 'DejaVu Sans Mono','Noto Sans Mono',monospace; font-size: 13.5px; padding: 16px 18px; line-height: 1.6; overflow: hidden; }
.term .p1 { color: #8ab4f8; font-weight: 700; }
.term .p2 { color: #81c995; font-weight: 700; }
.term .dim { color: #9aa0a6; }
.term .cmd { color: #ffffff; }
.term .hi { color: #fdd663; }
/* Configurer : barre latérale + panneau */
.config { display: flex; flex: 1; min-height: 0; }
.sidebar { width: 232px; flex: 0 0 232px; border-right: 1px solid #e2e1df; background: #f6f5f4; padding: 12px 8px; display: flex; flex-direction: column; gap: 2px; }
.side-item { display: flex; align-items: center; gap: 10px; padding: 9px 12px; border-radius: 9px; font-size: 13.5px; font-weight: 600; color: #3d3d3d; }
.side-item .si { width: 20px; text-align: center; color: #5a5a5a; font-size: 15px; }
.side-item.active { background: #3584e4; color: #ffffff; box-shadow: 0 1px 2px rgba(0,0,0,.12); }
.side-item.active .si { color: #ffffff; }
.config-pane { flex: 1; min-width: 0; padding: 16px 22px 14px 22px; display: flex; flex-direction: column; gap: 8px; overflow: hidden; }
.pane-head { display: flex; gap: 10px; align-items: center; }
.pane-head .pi { width: 34px; height: 34px; border-radius: 9px; background: #eaf2fc; color: #1c71d8; display: flex; align-items: center; justify-content: center; font-size: 18px; }
.pane-title { font-size: 19px; font-weight: 800; color: #1e1e1e; }
.pane-hint { font-size: 12.5px; color: #777; margin-top: 1px; }
.chips { display: flex; gap: 6px; }
.chip { padding: 6px 13px; border-radius: 99px; background: #ecebea; font-weight: 600; font-size: 12.5px; color: #444; }
.chip.active { background: #3584e4; color: #fff; }
.wall-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; }
.wall-card { background: #ffffff; border: 2px solid #e2e1df; border-radius: 11px; overflow: hidden; }
.wall-card.sel { border-color: #3584e4; box-shadow: 0 0 0 3px rgba(53,132,228,.15); }
.wall-card img { width: 100%; aspect-ratio: 16 / 9; object-fit: cover; display: block; background: #e9e8e7; }
.wall-card .wname { padding: 6px 8px; font-size: 11.5px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.preview-strip { display: flex; gap: 12px; align-items: flex-end; margin-top: 6px; }
.preview-strip .big { width: 250px; height: 132px; object-fit: cover; border-radius: 12px; border: 1px solid #deddda; box-shadow: 0 2px 8px rgba(0,0,0,.1); }
.wall-controls { display: flex; flex-direction: column; gap: 8px; flex: 1; }
.wall-controls .line { display: flex; gap: 8px; align-items: center; }
.wall-controls .label { font-size: 12.5px; color: #666; font-weight: 600; }
/* Paramètres / presets */
.settings-content { width: 760px; display: flex; flex-direction: column; gap: 10px; }
.config-pane .boxed { flex: 0 0 auto; }
#settings-scroll { overflow: hidden; flex: 1; }
#settings-scroll { overflow: hidden; flex: 1; }
.h2 { font-weight: 800; font-size: 14.5px; color: #2a2a2a; margin-top: 3px; }
.hint2 { color: #7b7b7b; font-size: 12px; }
.combo { display: flex; align-items: center; gap: 12px; padding: 7px 14px; border-bottom: 1px solid #efeeec; }
.combo:last-child { border-bottom: none; }
.combo .cbody { flex: 1; }
.combo .ct { font-weight: 700; font-size: 13.5px; }
.combo .cs { color: #7b7b7b; font-size: 12px; }
.combo .cval { background: #f1f0ef; border: 1px solid #deddda; border-radius: 8px; padding: 7px 12px; font-weight: 600; font-size: 12.5px; display: flex; gap: 22px; align-items: center; }
.switch { width: 42px; height: 24px; border-radius: 99px; background: #3584e4; position: relative; flex: 0 0 42px; }
.switch::after { content: ""; position: absolute; width: 18px; height: 18px; border-radius: 50%; background: #fff; top: 3px; right: 3px; box-shadow: 0 1px 2px rgba(0,0,0,.2); }
.switch.off { background: #cfcecc; }
.switch.off::after { right: auto; left: 3px; }
/* À propos */
.page-head { height: 50px; flex: 0 0 50px; display: flex; align-items: center; padding: 0 12px; gap: 10px;
  background: linear-gradient(#ffffff, #f3f2f1); border-bottom: 1px solid #deddda; }
.back { height: 34px; border-radius: 9px; padding: 0 11px; display: flex; gap: 7px; align-items: center; font-weight: 600; font-size: 13px; color: #333; background: #f0efee; }
.page-title { margin: 0 auto; text-align: center; line-height: 1.15; }
.page-title .pt { font-weight: 700; font-size: 14px; }
.page-title .ps { color: #777; font-size: 11.5px; }
.about { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 8px; padding: 20px 24px; }
.about img { width: 128px; height: 128px; object-fit: contain; }
.about .at { font-size: 26px; font-weight: 800; letter-spacing: -.2px; }
.about .av { color: #777; font-size: 13px; }
.about .ad { max-width: 560px; text-align: center; color: #3d3d3d; font-size: 13.5px; line-height: 1.5; margin-top: 4px; }
.about .links { display: flex; gap: 8px; margin-top: 6px; }
.about .links span { background: #ffffff; border: 1px solid #d6d5d3; border-radius: 99px; padding: 7px 14px; font-weight: 600; font-size: 12.5px; }
.about .credits { color: #7b7b7b; font-size: 12px; margin-top: 8px; }
@media (max-height: 760px) {
  .dialog .dbody { gap: 7px; padding: 10px 18px 14px 18px; }
  .gallery-main { height: 200px; }
  .dialog .headerbar { flex: 0 0 42px; height: 42px; }
  .thumbs img { width: 78px; height: 46px; }
  .ddesc { font-size: 12px; line-height: 1.36; }
  .btn { height: 33px; font-size: 12.5px; }
  .progbox { padding: 6px 9px; }
}
"""

SEGS = (("◉", "Parcourir", "browse"), ("↓", "Installés", "installed"), ("▣", "Configurer", "config"), (">_", "Terminal", "terminal"))


def header(active):
    return (
        '<div class="headerbar"><div class="hb-btn">☰</div><div class="switcher">'
        + "".join(
            f'<div class="seg {"active" if key == active else ""}"><span>{ico}</span>{label}</div>'
            for ico, label, key in SEGS
        )
        + '</div><div class="version">v0.3.0</div></div>'
    )


def page(title, body, active=None):
    top = header(active) if active else ""
    return f'''<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>{E(title)}</title><style>{CSS}</style></head>
<body><div class="window">{top}{body}</div></body></html>'''


def card(it, kind, installed=False, badge=None):
    badge_html = f'<div class="badge">{E(badge)}</div>' if badge else ('<div class="badge">Installé</div>' if installed else "")
    return f'''<div class="card">
      <img class="thumb" src="{E(it['preview'])}" alt="">
      <div class="body">
        <div class="title-row"><div class="name">{E(it['name'])}</div>{badge_html}</div>
        <div class="meta">{E(kind)}  ·  {fmt_dl(it['downloads'])} téléch.</div>
        <div class="summary">{E(it['summary'] or 'Thème pour le bureau GNOME')}</div>
      </div>
    </div>'''


# ------------------------------ Parcourir ---------------------------------
browse_items = [
    (gtk[0], "Thème GTK", True, None),
    (gtk[1], "Thème GTK", False, None),
    (icons[0], "Icônes", False, None),
    (shell[0], "Thème GNOME Shell", False, None),
    (cursors[0], "Curseurs", True, None),
    (walls[0], "Fond d'écran", False, None),
    (exts[0], "Extension GNOME", False, None),
    (gtk[3], "Thème GTK", False, None),
]
cards = "".join(card(it, kind, inst, badge) for it, kind, inst, badge in browse_items)
browse_html = page(
    "Parcourir",
    f'''<div class="content">
  <div class="controls">
    <div class="dropdown">Thèmes GTK <span class="chev">▾</span></div>
    <div class="search">⌕ Rechercher sur gnome-look.org…</div>
    <div class="dropdown">Popularité <span class="chev">▾</span></div>
    <div class="refresh">↻</div>
  </div>
  <div class="info">8 éléments affichés sur 2 460 · Thèmes GTK</div>
  <div class="grid">{cards}</div>
</div>''',
    active="browse",
)
(OUT / "browse.html").write_text(browse_html)

# ------------------------------ Fiche détaillée ---------------------------
it = gtk[0]
thumbs = [it["preview"], gtk[1]["preview"], gtk[3]["preview"]]
detail_dialog = f'''<div class="overlay"><div class="dialog">
  <div class="headerbar"><div class="hb-btn">✕</div>
    <div class="dtitle">{E(it['name'])}<small>Thème GTK · {E(it['typename'] or 'GTK3/4 Themes')}</small></div><div style="width:34px"></div></div>
  <div class="dbody">
    <div class="tabs"><div class="tab active">Description</div><div class="tab">Téléchargement</div></div>
    <img class="gallery-main" src="{E(it['preview'])}" alt="">
    <div class="thumbs">{''.join(f'<img class="{"sel" if i == 0 else ""}" src="{E(u)}" alt="">' for i, u in enumerate(thumbs))}</div>
    <div class="dmeta">{fmt_dl(it['downloads'])} téléchargements  ·  Auteur : vinceliuice  ·  Version : 2026.11  ·  Mis à jour : 2026-11-28</div>
    <div class="ddesc">Thème GTK 3 et GTK 4 élégant inspiré de macOS, avec thèmes sombre et clair pour GNOME, libadwaita et applications GTK. Trois fichiers sont proposés dans l'onglet Téléchargement. Installation automatique dans ~/.local/share/themes/WhiteSur-Dark.</div>
    <div class="progbox">
      <div class="progtext"><span>Installation de WhiteSur-Dark… 68 %</span><span>Copie des fichiers GTK…</span></div>
      <div class="progress-lg"><div></div></div>
    </div>
    <div class="actions">
      <button class="btn primary">↓ Installer</button>
      <button class="btn destructive">✕ Désinstaller</button>
      <button class="btn ghost">↗ Voir sur gnome-look.org</button>
    </div>
    <div class="path">Installé dans : ~/.local/share/themes/WhiteSur-Dark</div>
  </div>
</div></div>'''
(OUT / "detail.html").write_text(browse_html.replace("</body>", detail_dialog + "</body>"))

# ------------------------------ Installés ---------------------------------
installed_groups = [
    ("Thème GTK (2)", [
        ("◆", "WhiteSur Gtk Theme", "Installé le 22/12/2026 12:41 · 352 fichiers · ~/.local/share/themes/WhiteSur-Dark"),
        ("◆", "Orchis gtk theme", "Installé le 22/12/2026 12:39 · 296 fichiers · ~/.local/share/themes/Orchis-Dark"),
    ]),
    ("Icônes (1)", [("◆", "Papirus", "Installé le 22/12/2026 12:40 · 18 402 fichiers · ~/.local/share/icons/Papirus")]),
    ("Curseurs (1)", [("➜", "WhiteSur cursors", "Installé le 22/12/2026 12:42 · 512 fichiers · ~/.local/share/icons/WhiteSur-cursors")]),
    ("Fond d'écran (1)", [("▣", "All Big Sur Wallpapers", "Installé le 22/12/2026 12:43 · 1 108 fichiers · ~/.local/share/backgrounds/All Big Sur Wallpapers")]),
    ("Extension GNOME (1)", [("⚙", "Logo Menu", "Installé le 22/12/2026 12:44 · 46 fichiers · ~/.local/share/gnome-shell/extensions/logo-menu@gnome-shell-extensions.aryx.space")]),
]
sections = ""
for title, rows in installed_groups:
    row_html = "".join(
        f'<div class="row"><div class="ico">{ico}</div><div class="info2"><div class="rname">{E(name)}</div><div class="rsub">{E(sub)}</div></div><div class="trash">✕</div></div>'
        for ico, name, sub in rows
    )
    sections += f'<div class="sect">{E(title)}</div><div class="boxed">{row_html}</div>'
installed_html = page(
    "Installés",
    f'''<div class="content"><div class="listwrap"><div class="list">{sections}
<div class="summary-line">7 élément(s) installé(s) — dossier de données : /home/user/.local/share</div></div></div></div>''',
    active="installed",
)
(OUT / "installed.html").write_text(installed_html)

# ------------------------------ Configurer : fond d'écran ----------------
side_items = [
    ("◆", "Thème GTK"), ("▣", "Thème GNOME Shell"), ("◆", "Icônes"), ("➜", "Curseurs de souris"),
    ("▧", "Fond d'écran"), ("⚙", "Extensions GNOME"), ("⚙", "Paramètres"), ("▤", "Presets et sauvegardes"),
]


def sidebar(active):
    return '<div class="sidebar">' + "".join(
        f'<div class="side-item {"active" if name == active else ""}"><span class="si">{ico}</span>{E(name)}</div>'
        for ico, name in side_items
    ) + '</div>'


wall_items = [walls[i] for i in (0, 1, 2, 3, 4, 5)] if len(walls) >= 6 else walls
wall_cards = "".join(
    f'<div class="wall-card {"sel" if i == 0 else ""}"><img src="{E(w["preview"])}" alt=""><div class="wname">{E(w["name"])}</div></div>'
    for i, w in enumerate(wall_items[:8])
)
config_html = page(
    "Configurer — Fond d'écran",
    f'''<div class="content"><div class="config">{sidebar("Fond d'écran")}
  <div class="config-pane">
    <div class="pane-head"><div class="pi">▧</div><div><div class="pane-title">Fond d'écran</div>
      <div class="pane-hint">Choisissez une source, cliquez sur une image, réglez l'adaptation à l'écran puis cliquez sur « Appliquer le fond d'écran ».</div></div></div>
    <div class="chips"><div class="chip active">Mes fonds</div><div class="chip">Mes images</div><div class="chip">Système</div></div>
    <div class="wall-grid">{wall_cards}</div>
    <div class="preview-strip">
      <img class="big" src="{E(wall_items[0]['preview'])}" alt="">
      <div class="wall-controls">
        <div class="label">Adaptation à l'écran</div>
        <div class="dropdown">Zoom (remplir l'écran) <span class="chev">▾</span></div>
        <div class="hint2">L'image s'adapte au bureau et à l'écran de verrouillage.</div>
        <div class="line"><button class="btn primary">Appliquer le fond d'écran</button><button class="btn ghost">Ouvrir le dossier</button></div>
      </div>
    </div>
  </div>
</div></div>''',
    active="config",
)
(OUT / "config.html").write_text(config_html)

# ------------------------------ Presets et sauvegardes --------------------
preset_rows = [
    ("Bureau sombre WhiteSur", "Thème GTK : WhiteSur-Dark · Icônes : Papirus · Curseurs : WhiteSur-cursors · 3 extensions · 1 fond d'écran · Enregistré le 22/12/2026"),
    ("Configuration claire", "Thème GTK : Adwaita · Icônes : Adwaita · Curseurs : Adwaita · 1 extension · 1 fond d'écran · Enregistré le 21/12/2026"),
]
presets_rows_html = "".join(
    f'<div class="row"><div class="ico">▤</div><div class="info2"><div class="rname">{E(n)}</div><div class="rsub">{E(s)}</div></div><button class="btn small ghost" style="margin-left:0">Appliquer</button><div class="trash">✕</div></div>'
    for n, s in preset_rows
)
preset_actions = [
    ("▤", "Enregistrer le preset actuel", "Capture les réglages GNOME actuels, les polices, les extensions activées et les réglages de l'application.", "Enregistrer"),
    ("⇧", "Exporter le preset (.json)", "Enregistre la configuration dans un simple fichier JSON, sans les fichiers des thèmes.", "Exporter"),
    ("▣", "Sauvegarder le thème complet (.zip)", "Archive ZIP avec le preset et tous les fichiers : thèmes, icônes, curseurs, fonds d'écran et extensions installés.", "Sauvegarder"),
    ("⇩", "Importer un fichier (.json ou .zip)", "Applique un preset exporté, ou restaure une sauvegarde complète en recopiant les fichiers manquants.", "Importer"),
]
preset_actions_html = "".join(
    f'<div class="row"><div class="ico">{ico}</div><div class="info2"><div class="rname">{E(t)}</div><div class="rsub">{E(s)}</div></div><button class="btn small">{E(b)}</button></div>'
    for ico, t, s, b in preset_actions
)
presets_html = page(
    "Configurer — Presets et sauvegardes",
    f'''<div class="content"><div class="config">{sidebar("Presets et sauvegardes")}
  <div class="config-pane">
    <div class="pane-head"><div class="pi">▤</div><div><div class="pane-title">Presets et sauvegardes</div>
      <div class="pane-hint">Enregistrez votre configuration complète (thème GTK et Shell, icônes, curseurs, fond d'écran, polices, extensions, réglages de l'application) et restaurez-la plus tard.</div></div></div>
    <div class="h2">Presets enregistrés</div>
    <div class="boxed">{presets_rows_html}</div>
    <div class="h2">Actions</div>
    <div class="boxed">{preset_actions_html}</div>
  </div>
</div></div>''',
    active="config",
)
(OUT / "presets.html").write_text(presets_html)

# ------------------------------ Paramètres --------------------------------
def combo_row(title, sub, value=""):
    right = f'<div class="cval">{E(value)} <span style="color:#888">▾</span></div>' if value else ""
    return f'<div class="combo"><div class="cbody"><div class="ct">{E(title)}</div><div class="cs">{E(sub)}</div></div>{right}</div>'


def switch_row(title, sub, on=True):
    return f'<div class="combo"><div class="cbody"><div class="ct">{E(title)}</div><div class="cs">{E(sub)}</div></div><div class="switch {"on" if on else "off"}"></div></div>'


font_rows = "".join(
    f'<div class="row" style="padding:7px 14px"><div class="ico">Aa</div><div class="info2"><div class="rname">{E(name)}</div><div class="rsub">{E(val)}</div></div><button class="btn small">Choisir…</button></div>'
    for name, val in (
        ("Police de l'interface", "Cantarell 11"),
        ("Police des documents", "Cantarell 11"),
        ("Police à chasse fixe (terminal)", "Source Code Pro 10"),
        ("Police des barres de titre", "Cantarell Bold 11"),
    )
)
settings_html = page(
    "Configurer — Paramètres",
    f'''<div class="content"><div class="config" style="font-size:13px">{sidebar("Paramètres")}
  <div class="config-pane" style="gap:5px;padding-top:12px">
    <div class="pane-head"><div class="pi">⚙</div><div><div class="pane-title">Paramètres de l'application</div>
      <div class="pane-hint">Choisissez comment ouvrir les fiches, les boutons de la barre de titre et les polices d'écriture de GNOME.</div></div></div>
    <div class="h2" style="font-size:13px;margin-top:0">Langue</div>
    <div class="boxed">{combo_row("Langue de l'application", "Langue de l'interface. L'application redémarre pour appliquer le changement.", "Français")}</div>
    <div class="h2" style="font-size:13px;margin-top:0">Affichage des fiches</div>
    <div class="boxed">{combo_row("Ouvrir les fiches d'éléments en", "Plein écran dans la fenêtre (avec bouton Retour) ou popup", "Dans la fenêtre")}</div>
    <div class="h2" style="font-size:13px;margin-top:0">Barre de titre</div>
    <div class="boxed">{switch_row("Afficher le bouton Réduire", "")}{switch_row("Afficher le bouton Maximiser", "")}{switch_row("Placer les boutons à gauche", "Désactivé : les boutons sont à droite", False)}</div>
    <div class="h2" style="font-size:13px;margin-top:0">Polices d'écriture</div>
    <div class="boxed">{font_rows}</div>
    <div class="h2" style="margin-top:1px">Désinstallation</div>
    <div class="row" style="background:#fff;border:1px solid #e2e1df;border-radius:12px;padding:7px 12px">
      <div class="ico" style="background:#fdeaea;color:#c01c28">✕</div>
      <div class="info2"><div class="rname">Désinstaller Fedora Theme Studio</div><div class="rsub">Vous pouvez aussi supprimer les presets et réglages de l'application.</div></div>
      <button class="btn small destructive">Désinstaller…</button>
    </div>
  </div>
</div></div>''',
    active="config",
)
(OUT / "settings.html").write_text(settings_html)

# ------------------------------ À propos ----------------------------------
about_html = page(
    "À propos",
    '''<div class="page-head"><div class="back">‹ Retour</div>
      <div class="page-title"><div class="pt">À propos</div><div class="ps">Fedora Theme Studio 0.3.0</div></div><div style="width:74px"></div></div>
    <div class="about">
      <img src="app-icon.png" alt="Icône Fedora Theme Studio">
      <div class="at">Fedora Theme Studio</div>
      <div class="av">Version 0.3.0</div>
      <div class="ad">Téléchargez et installez des thèmes GTK, GNOME Shell, des icônes, des curseurs, des fonds d'écran et des extensions depuis gnome-look.org et extensions.gnome.org, avec aperçus, terminal intégré, barres de progression et mises à jour automatiques.</div>
      <div class="links"><span>Dépôt GitHub</span><span>Signaler un problème</span></div>
      <div class="credits">Développé par nexgen999 · Licence MIT · Interface GTK 4 et Libadwaita pour Fedora 45 sous GNOME.</div>
    </div>''',
)
(OUT / "about.html").write_text(about_html)

# ------------------------------ Terminal ----------------------------------
terminal_html = page(
    "Terminal",
    f'''<div class="content">
  <div class="tbar"><div class="t">Terminal intégré</div><div class="hint">Shell de l'utilisateur dans votre dossier personnel. Le journal des opérations s'affiche au-dessus.</div><div class="clr">Effacer le journal</div></div>
  <div class="journal">
    <div>[12:41:02] Fedora Theme Studio 0.3.0 démarré.</div>
    <div>[12:41:02] Dossier d'installation : /home/user/.local/share</div>
    <div>[12:41:05] Installation de « WhiteSur Gtk Theme » (Thème GTK)…</div>
    <div>[12:41:07] Téléchargement… 18,4 Mo</div>
    <div class="ok">[12:41:09] « WhiteSur Gtk Theme » installé (352 fichiers) : /home/user/.local/share/themes/WhiteSur-Dark</div>
    <div>[12:41:12] Recherche de mises à jour sur GitHub (nexgen999/PS5-Fedora_Desktop_Themer)…</div>
    <div>[12:41:14] Aucune mise à jour disponible (version 0.3.0).</div>
    <div>[12:41:18] Preset « Bureau sombre WhiteSur » enregistré.</div>
    <div class="err">[12:41:20] ERREUR : Trop de requêtes envoyées à gnome-look.org. Réessayez dans quelques minutes.</div>
  </div>
  <div class="term">
    <div><span class="p1">user@fedora</span>:<span class="p2">~</span>$ <span class="cmd">neofetch --off</span></div>
    <div><span class="hi">OS</span>: Fedora Linux 45 (Workstation Edition) x86_64</div>
    <div><span class="hi">Kernel</span>: 6.19.4-200.fc45.x86_64</div>
    <div><span class="hi">DE</span>: GNOME 49 (Wayland)</div>
    <div><span class="hi">Theme</span>: WhiteSur-Dark [GTK3/4]</div>
    <div><span class="hi">Icons</span>: Papirus [GTK]</div>
    <div><span class="hi">Cursor</span>: WhiteSur-cursors</div>
    <div>&nbsp;</div>
    <div><span class="p1">user@fedora</span>:<span class="p2">~</span>$ <span class="cmd">ls ~/.local/share/themes</span></div>
    <div class="dim">WhiteSur-Dark  Orchis-Dark  Flat-Remix-GNOME-Dark</div>
    <div><span class="p1">user@fedora</span>:<span class="p2">~</span>$ <span class="cmd">gsettings set org.gnome.desktop.interface gtk-theme 'WhiteSur-Dark'</span></div>
    <div><span class="p1">user@fedora</span>:<span class="p2">~</span>$ <span class="cmd">▋</span></div>
  </div>
</div>''',
    active="terminal",
)
(OUT / "terminal.html").write_text(terminal_html)

print("mockups written:", sorted(p.name for p in OUT.iterdir()))
