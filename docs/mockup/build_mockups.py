"""Génère les maquettes HTML (captures d'écran du README) à partir de l'API gnome-look.org.

Usage : python3 docs/mockup/build_mockups.py [dossier_sortie]
"""
import html
import json
import pathlib
import sys
import urllib.request

OUT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/mockup")
OUT.mkdir(parents=True, exist_ok=True)

CATS = {135: "GTK", 134: "Shell", 132: "Icons", 107: "Cursors", 300: "Wallpapers", 156: "Extensions"}
CACHE = pathlib.Path("/tmp/mock_items.json")


def load_items() -> dict:
    if CACHE.is_file():
        return json.loads(CACHE.read_text())
    out = {}
    for cid, label in CATS.items():
        url = f"https://api.gnome-look.org/ocs/v1/content/data?format=json&categories={cid}&pagesize=8&sortmode=down"
        req = urllib.request.Request(
            url, headers={"User-Agent": "FedoraThemeStudio/0.1 (+https://github.com/nexgen999/PS5-Fedora_Desktop_Themer)"}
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
        out[str(cid)] = items[:6]
    CACHE.write_text(json.dumps(out))
    return out


data = load_items()
gtk, shell, icons, cursors, walls, exts = (data[k] for k in ("135", "134", "132", "107", "300", "156"))
E = html.escape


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
.hb-btn { width: 34px; height: 34px; border-radius: 9px; display: flex; align-items: center; justify-content: center; color: #444; font-size: 17px; }
.switcher { margin: 0 auto; background: #e8e7e6; border-radius: 10px; padding: 3px; display: flex; gap: 2px; }
.switcher .seg { padding: 6px 16px; border-radius: 8px; color: #555; display: flex; gap: 7px; align-items: center; font-weight: 600; font-size: 13.5px; }
.switcher .seg.active { background: #ffffff; color: #1e1e1e; box-shadow: 0 1px 3px rgba(0,0,0,.16); }
.content { flex: 1 1 auto; overflow: hidden; display: flex; flex-direction: column; }
.controls { display: flex; gap: 8px; padding: 12px 14px 8px 14px; align-items: center; }
.dropdown, .refresh { height: 36px; background: #ffffff; border: 1px solid #d6d5d3; border-radius: 9px; padding: 0 12px; display: flex; align-items: center; gap: 10px; font-weight: 600; font-size: 13px; color: #2b2b2b; }
.dropdown .chev { color: #888; font-size: 11px; }
.search { flex: 1; height: 36px; background: #ffffff; border: 1px solid #d6d5d3; border-radius: 9px; display: flex; align-items: center; gap: 8px; padding: 0 12px; color: #8a8a8a; }
.info { padding: 2px 18px 10px 18px; color: #7c7c7c; font-size: 12px; }
.grid { padding: 0 14px 14px 14px; display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; flex: 1; align-content: start; overflow: hidden; }
.card { background: #ffffff; border: 1px solid #e2e1df; border-radius: 12px; overflow: hidden; display: flex; flex-direction: column; box-shadow: 0 1px 2px rgba(0,0,0,.04); }
.card .thumb { aspect-ratio: 16 / 9; width: 100%; object-fit: cover; background: #ecebea; display: block; }
.card .body { padding: 9px 12px 11px 12px; display: flex; flex-direction: column; gap: 3px; }
.card .title-row { display: flex; align-items: center; gap: 6px; }
.card .name { font-weight: 700; font-size: 14px; flex: 1; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.badge { background: #e2f4e8; color: #1b7a3d; border-radius: 99px; padding: 1px 8px; font-size: 11px; font-weight: 700; }
.card .meta { color: #7b7b7b; font-size: 12px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.card .summary { color: #8b8b8b; font-size: 11.5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.overlay { position: fixed; inset: 0; background: rgba(20,20,24,.42); display: flex; align-items: center; justify-content: center; }
.dialog { width: 760px; max-height: 90vh; background: #fafafa; border-radius: 16px; overflow: hidden; box-shadow: 0 18px 60px rgba(0,0,0,.35); display: flex; flex-direction: column; border: 1px solid rgba(0,0,0,.12); }
.dialog .headerbar { flex: 0 0 48px; height: 48px; }
.dialog .dtitle { margin: 0 auto; text-align: center; line-height: 1.15; }
.dialog .dtitle small { display: block; color: #777; font-weight: 400; font-size: 11.5px; }
.dialog .dbody { padding: 14px 20px 18px 20px; overflow: hidden; display: flex; flex-direction: column; gap: 11px; }
.gallery-main { width: 100%; height: 300px; border-radius: 12px; object-fit: cover; background: #e9e8e7; display: block; }
.thumbs { display: flex; gap: 6px; margin-top: 7px; }
.thumbs img { width: 96px; height: 58px; object-fit: cover; border-radius: 8px; border: 2px solid transparent; background: #e9e8e7; }
.thumbs img.sel { border-color: #3584e4; }
.dmeta { color: #7b7b7b; font-size: 12px; }
.dheading { font-weight: 700; font-size: 14.5px; margin-top: 2px; }
.ddesc { font-size: 13px; line-height: 1.45; color: #333; }
.progbox { background: #eef5fd; border: 1px solid #cfe0f4; border-radius: 10px; padding: 10px 12px; display: flex; flex-direction: column; gap: 7px; }
.progtext { display: flex; justify-content: space-between; font-size: 12px; color: #23538f; }
.progress-lg { height: 8px; border-radius: 99px; background: #d3e3f5; overflow: hidden; }
.progress-lg > div { height: 100%; width: 68%; background: #3584e4; border-radius: 99px; }
.actions { display: flex; align-items: center; gap: 10px; margin-top: 2px; }
.btn { height: 38px; border-radius: 99px; padding: 0 18px; display: inline-flex; align-items: center; gap: 8px; font-weight: 700; font-size: 13.5px; border: none; }
.btn.primary { background: #3584e4; color: #fff; box-shadow: 0 1px 2px rgba(0,0,0,.15); }
.btn.destructive { background: #fdeaea; color: #c01c28; border: 1px solid #f4c7ca; }
.btn.ghost { background: #ffffff; color: #2b2b2b; border: 1px solid #d6d5d3; margin-left: auto; }
.path { color: #7b7b7b; font-size: 12px; font-family: 'DejaVu Sans Mono', monospace; }
.listwrap { padding: 18px 0 10px 0; overflow: hidden; flex: 1; display: flex; flex-direction: column; align-items: center; }
.list { width: 820px; display: flex; flex-direction: column; gap: 13px; }
.sect { font-weight: 700; font-size: 15px; color: #2a2a2a; }
.boxed { background: #ffffff; border: 1px solid #e2e1df; border-radius: 14px; overflow: hidden; box-shadow: 0 1px 2px rgba(0,0,0,.04); }
.row { display: flex; align-items: center; gap: 12px; padding: 12px 14px; border-bottom: 1px solid #efeeec; }
.row:last-child { border-bottom: none; }
.row .ico { width: 34px; height: 34px; border-radius: 9px; background: #eaf2fc; color: #1c71d8; display: flex; align-items: center; justify-content: center; font-size: 17px; flex: 0 0 34px; }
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
@media (max-height: 760px) {
  .dialog .dbody { gap: 7px; padding: 10px 18px 14px 18px; }
  .gallery-main { height: 210px; }
  .dialog .headerbar { flex: 0 0 42px; height: 42px; }
  .thumbs img { width: 80px; height: 48px; }
  .ddesc { font-size: 12.5px; line-height: 1.38; }
  .btn { height: 34px; font-size: 13px; }
  .progbox { padding: 7px 10px; }
}
@media (max-width: 900px) {
  .grid { grid-template-columns: repeat(3, 1fr); }
}
"""


def header(active):
    segs = [("◉", "Parcourir", "browse"), ("⬇", "Installés", "installed"), ("▣", "Terminal", "terminal")]
    return '<div class="headerbar"><div class="hb-btn">☰</div><div class="switcher">' + "".join(
        f'<div class="seg {"active" if key == active else ""}"><span>{ico}</span>{label}</div>' for ico, label, key in segs
    ) + '</div><div style="width:34px"></div></div>'


def card(it, kind, installed=False):
    return f'''<div class="card">
      <img class="thumb" src="{E(it['preview'])}" alt="">
      <div class="body">
        <div class="title-row"><div class="name">{E(it['name'])}</div>{'<div class="badge">Installé</div>' if installed else ''}</div>
        <div class="meta">{E(kind)}  ·  {fmt_dl(it['downloads'])} téléch.</div>
        <div class="summary">{E(it['summary'] or 'Thème pour le bureau GNOME')}</div>
      </div>
    </div>'''


browse_items = [
    (gtk[0], "Thème GTK", True), (gtk[1], "Thème GTK", False), (icons[0], "Icônes", False), (shell[0], "Thème GNOME Shell", False),
    (cursors[0], "Curseurs", True), (walls[0], "Fond d'écran", False), (gtk[3], "Thème GTK", False), (exts[3], "Extension GNOME", False),
]
cards = "".join(card(it, kind, inst) for it, kind, inst in browse_items)
browse_html = f'''<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>Parcourir</title><style>{CSS}</style></head>
<body><div class="window">{header("browse")}
<div class="content">
  <div class="controls">
    <div class="dropdown">Thèmes GTK <span class="chev">▾</span></div>
    <div class="search">⌕ Rechercher sur gnome-look.org…</div>
    <div class="dropdown">Popularité <span class="chev">▾</span></div>
    <div class="refresh">↻</div>
  </div>
  <div class="info">8 éléments affichés sur 2 460 · Thèmes GTK</div>
  <div class="grid">{cards}</div>
</div></div></body></html>'''
(OUT / "browse.html").write_text(browse_html)

it = gtk[0]
thumbs = [it["preview"], gtk[1]["preview"], gtk[3]["preview"]]
detail_dialog = f'''<div class="overlay"><div class="dialog">
  <div class="headerbar"><div class="hb-btn">✕</div>
    <div class="dtitle">{E(it['name'])}<small>Thème GTK · {E(it['typename'] or 'GTK3/4 Themes')}</small></div><div style="width:34px"></div></div>
  <div class="dbody">
    <img class="gallery-main" src="{E(it['preview'])}" alt="">
    <div class="thumbs">{''.join(f'<img class="{"sel" if i == 0 else ""}" src="{E(u)}" alt="">' for i, u in enumerate(thumbs))}</div>
    <div class="dmeta">{fmt_dl(it['downloads'])} téléchargements  ·  Taille : 18,4 Mo  ·  Auteur : vinceliuice  ·  Mis à jour : 2026-11-28</div>
    <div class="dheading">Description</div>
    <div class="ddesc">Thème GTK 3 et GTK 4 élégant inspiré de macOS, avec thèmes sombre et clair pour GNOME, libadwaita, GNOME Shell et applications GTK. Installation automatique dans ~/.local/share/themes/WhiteSur-Dark.</div>
    <div class="progbox">
      <div class="progtext"><span>Installation de WhiteSur-Dark… 68 %</span><span>Copie des fichiers GTK…</span></div>
      <div class="progress-lg"><div></div></div>
    </div>
    <div class="actions">
      <button class="btn primary">⬇ Installer</button>
      <button class="btn destructive">🗑 Désinstaller</button>
      <button class="btn ghost">↗ Voir sur gnome-look.org</button>
    </div>
    <div class="path">Installé dans : ~/.local/share/themes/WhiteSur-Dark</div>
  </div>
</div></div>'''
(OUT / "detail.html").write_text(browse_html.replace("</body>", detail_dialog + "</body>"))

installed_groups = [
    ("Thème GTK (2)", [
        ("◈", "WhiteSur Gtk Theme", "Installé le 22/12/2026 12:41 · 352 fichiers · ~/.local/share/themes/WhiteSur-Dark"),
        ("◈", "Orchis gtk theme", "Installé le 22/12/2026 12:39 · 296 fichiers · ~/.local/share/themes/Orchis-Dark"),
    ]),
    ("Icônes (1)", [("✦", "Papirus", "Installé le 22/12/2026 12:40 · 18 402 fichiers · ~/.local/share/icons/Papirus")]),
    ("Curseurs (1)", [("➤", "WhiteSur cursors", "Installé le 22/12/2026 12:42 · 512 fichiers · ~/.local/share/icons/WhiteSur-cursors")]),
    ("Fond d'écran (1)", [("▣", "All Big Sur Wallpapers", "Installé le 22/12/2026 12:43 · 1 108 fichiers · ~/.local/share/backgrounds/All Big Sur Wallpapers")]),
    ("Extension GNOME (1)", [("⚙", "Logo Menu", "Installé le 22/12/2026 12:44 · 46 fichiers · ~/.local/share/gnome-shell/extensions/logo-menu@gnome-shell-extensions.aryx.space")]),
]
sections = ""
for title, rows in installed_groups:
    row_html = "".join(
        f'<div class="row"><div class="ico">{ico}</div><div class="info2"><div class="rname">{E(name)}</div><div class="rsub">{E(sub)}</div></div><div class="trash">🗑</div></div>'
        for ico, name, sub in rows
    )
    sections += f'<div class="sect">{E(title)}</div><div class="boxed">{row_html}</div>'
installed_html = f'''<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>Installés</title><style>{CSS}</style></head>
<body><div class="window">{header("installed")}
<div class="content"><div class="listwrap"><div class="list">{sections}
<div class="summary-line">6 élément(s) installé(s) — dossier de données : /home/user/.local/share</div></div></div></div>
</div></body></html>'''
(OUT / "installed.html").write_text(installed_html)

terminal_html = f'''<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>Terminal</title><style>{CSS}</style></head>
<body><div class="window">{header("terminal")}
<div class="content">
  <div class="tbar"><div class="t">Terminal intégré</div><div class="hint">Shell de l'utilisateur dans votre dossier personnel. Le journal des opérations s'affiche au-dessus.</div><div class="clr">Effacer le journal</div></div>
  <div class="journal">
    <div>[12:41:02] Fedora Theme Studio 0.1.0 démarré.</div>
    <div>[12:41:02] Dossier d'installation : /home/user/.local/share</div>
    <div>[12:41:05] Installation de « WhiteSur Gtk Theme » (Thème GTK)…</div>
    <div>[12:41:07] Téléchargement… 18,4 Mo</div>
    <div class="ok">[12:41:09] « WhiteSur Gtk Theme » installé (352 fichiers) : /home/user/.local/share/themes/WhiteSur-Dark</div>
    <div>[12:41:12] Recherche de mises à jour sur GitHub (nexgen999/PS5-Fedora_Desktop_Themer)…</div>
    <div>[12:41:14] Aucune mise à jour disponible (version 0.1.0).</div>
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
</div></div></body></html>'''
(OUT / "terminal.html").write_text(terminal_html)
print("mockups written:", sorted(p.name for p in OUT.iterdir()))
