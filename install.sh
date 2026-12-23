#!/usr/bin/env bash
# Installation locale de Fedora Theme Studio (sans root pour l'application) :
#   ./install.sh                  installe l'application dans ~/.local
#   ./install.sh --skip-deps      n'installe pas les paquets Fedora manquants
#   ./install.sh --uninstall      retire l'application (les thèmes installés sont conservés)
#
# Installation directe depuis GitHub :
#   curl -fsSL https://raw.githubusercontent.com/nexgen999/PS5-Fedora_Desktop_Themer/main/install.sh | bash
set -euo pipefail

APP_ID="io.github.nexgen999.FedoraThemeStudio"
APP_VERSION="0.3.1"
REPO="nexgen999/PS5-Fedora_Desktop_Themer"
PREFIX="${XDG_DATA_HOME:-$HOME/.local/share}"
BIN_DIR="$HOME/.local/bin"
APP_DIR="$PREFIX/fedora-theme-studio/app"
FEDORA_PACKAGES=(python3-gobject gtk4 libadwaita vte291-gtk4)

SKIP_DEPS=0
if [[ "${1:-}" == "--skip-deps" ]]; then
  SKIP_DEPS=1
  shift || true
fi

BOOT_TMP=""
cleanup() {
  if [[ -n "${BOOT_TMP:-}" ]]; then rm -rf "$BOOT_TMP"; fi
  if [[ -n "${STAGE:-}" ]]; then rm -rf "$STAGE"; fi
  return 0
}
trap cleanup EXIT

if [[ "${1:-}" == "--uninstall" ]]; then
  rm -rf "$APP_DIR"
  rm -f "$BIN_DIR/fedora-theme-studio"
  rm -f "$PREFIX/applications/$APP_ID.desktop"
  rm -f "$PREFIX/metainfo/$APP_ID.metainfo.xml"
  rm -f "$PREFIX/icons/hicolor/scalable/apps/$APP_ID.svg"
  rm -f "$PREFIX/icons/hicolor/512x512/apps/$APP_ID.png"
  rm -f "$PREFIX/icons/hicolor/256x256/apps/$APP_ID.png"
  echo "Fedora Theme Studio désinstallé. Vos thèmes restent dans $PREFIX/themes, $PREFIX/icons, etc."
  exit 0
fi

# ---------------------------------------------------------------------------
# 1. Composants système nécessaires (installation automatique avec dnf)
# ---------------------------------------------------------------------------
deps_missing() {
  python3 - <<'PY'
import subprocess, sys
checks = [
    ("python3-gobject", "import gi"),
    ("gtk4", "import gi; gi.require_version('Gtk', '4.0'); from gi.repository import Gtk"),
    ("libadwaita", "import gi; gi.require_version('Adw', '1'); from gi.repository import Adw"),
    ("vte291-gtk4", "import gi; gi.require_version('Vte', '3.91'); from gi.repository import Vte"),
]
missing = []
for pkg, code in checks:
    r = subprocess.run([sys.executable, "-c", code], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if r.returncode != 0:
        missing.append(pkg)
print(" ".join(missing))
PY
}

run_as_root() {
  if [[ "$(id -u)" -eq 0 ]]; then
    "$@"
  elif [[ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]] && command -v pkexec >/dev/null 2>&1; then
    pkexec "$@" || { echo "pkexec a échoué, tentative avec sudo…"; sudo "$@"; }
  elif command -v sudo >/dev/null 2>&1; then
    sudo "$@"
  elif command -v pkexec >/dev/null 2>&1; then
    pkexec "$@"
  else
    return 1
  fi
}

if [[ "$SKIP_DEPS" -eq 0 ]]; then
  if ! command -v python3 >/dev/null 2>&1; then
    echo "python3 est introuvable. Installez-le avec : sudo dnf install -y python3 python3-gobject gtk4 libadwaita vte291-gtk4"
    exit 1
  fi
  MISSING="$(deps_missing || true)"
  if [[ -n "$MISSING" ]]; then
    echo "Composants manquants : $MISSING"
    if command -v dnf >/dev/null 2>&1; then
      echo "Installation automatique : sudo dnf install -y ${FEDORA_PACKAGES[*]}"
      if ! run_as_root dnf install -y "${FEDORA_PACKAGES[@]}"; then
        echo "Échec de l'installation automatique des composants."
        echo "Installez-les manuellement : sudo dnf install -y ${FEDORA_PACKAGES[*]}"
        exit 1
      fi
      STILL="$(deps_missing || true)"
      if [[ -n "$STILL" ]]; then
        echo "Composants toujours manquants : $STILL"
        echo "Installez-les manuellement : sudo dnf install -y ${FEDORA_PACKAGES[*]}"
        exit 1
      fi
      echo "Composants installés."
    else
      echo "dnf est introuvable : installez manuellement python3-gobject gtk4 libadwaita vte291-gtk4."
      exit 1
    fi
  fi
fi

# ---------------------------------------------------------------------------
# 2. Récupération minimale de l'application si le script est lancé seul
# ---------------------------------------------------------------------------
SCRIPT_DIR=""
if [[ -n "${BASH_SOURCE[0]:-}" && -f "${BASH_SOURCE[0]}" ]]; then
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fi
SRC_DIR="$SCRIPT_DIR"

if [[ -z "$SRC_DIR" || ! -d "$SRC_DIR/src/fedora_theme_studio" ]]; then
  BOOT_TMP="$(mktemp -d)"
  # URL fixe : toujours la dernière release publiée (archive au nom stable « latest »).
  ASSET_URL="https://github.com/$REPO/releases/latest/download/fedora-theme-studio-latest.zip"
  echo "Téléchargement de l'archive minimale de l'application ($APP_VERSION)…"
  if curl -fsSL "$ASSET_URL" -o "$BOOT_TMP/app.zip" 2>/dev/null && unzip -q "$BOOT_TMP/app.zip" -d "$BOOT_TMP/app"; then
    SRC_DIR="$BOOT_TMP/app"
  else
    echo "Archive de release indisponible, clonage du dépôt (profondeur 1)…"
    git clone --depth 1 "https://github.com/$REPO.git" "$BOOT_TMP/repo"
    SRC_DIR="$BOOT_TMP/repo"
  fi
fi

# ---------------------------------------------------------------------------
# 3. Installation de l'application dans ~/.local
# ---------------------------------------------------------------------------
echo "Installation de Fedora Theme Studio $APP_VERSION dans $APP_DIR…"
STAGE="$(mktemp -d)"

cp -r "$SRC_DIR/src" "$STAGE/src"
cp -r "$SRC_DIR/data" "$STAGE/data"
cp -r "$SRC_DIR/bin" "$STAGE/bin"
cp "$SRC_DIR/CHANGELOG.md" "$STAGE/CHANGELOG.md"
find "$STAGE" -type d -name "__pycache__" -prune -exec rm -rf {} +
chmod +x "$STAGE/bin/fedora-theme-studio"

rm -rf "$APP_DIR"
mkdir -p "$(dirname "$APP_DIR")"
mv "$STAGE" "$APP_DIR"
STAGE=""

mkdir -p "$BIN_DIR" "$PREFIX/applications" "$PREFIX/metainfo" \
  "$PREFIX/icons/hicolor/scalable/apps" "$PREFIX/icons/hicolor/256x256/apps"

cat > "$BIN_DIR/fedora-theme-studio" <<EOF
#!/usr/bin/env bash
exec "$APP_DIR/bin/fedora-theme-studio" "\$@"
EOF
chmod +x "$BIN_DIR/fedora-theme-studio"

sed -e "s|@BIN@|$BIN_DIR/fedora-theme-studio|g" -e "s|@ICON@|$APP_ID|g" \
  "$APP_DIR/data/$APP_ID.desktop" > "$PREFIX/applications/$APP_ID.desktop"
cp "$APP_DIR/data/$APP_ID.metainfo.xml" "$PREFIX/metainfo/$APP_ID.metainfo.xml"
cp "$APP_DIR/data/$APP_ID.svg" "$PREFIX/icons/hicolor/scalable/apps/$APP_ID.svg"
cp "$APP_DIR/data/$APP_ID.png" "$PREFIX/icons/hicolor/256x256/apps/$APP_ID.png"
rm -f "$PREFIX/icons/hicolor/512x512/apps/$APP_ID.png"

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$PREFIX/applications" >/dev/null 2>&1 || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -f -t "$PREFIX/icons/hicolor" >/dev/null 2>&1 || true
fi

echo "Installation terminée."
echo "Lancez l'application depuis le menu « Fedora Theme Studio » ou avec : $BIN_DIR/fedora-theme-studio"
if [[ ":$PATH:" != *":$BIN_DIR:"* ]]; then
  echo "Note : $BIN_DIR n'est pas dans votre PATH. Ajoutez-le ou utilisez le lanceur du menu."
fi
