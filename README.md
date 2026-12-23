<h1 align="center">Fedora Theme Studio</h1>

<p align="center">
  <img src="data/io.github.nexgen999.FedoraThemeStudio.png" alt="Icône Fedora Theme Studio" width="140" height="140">
</p>

<p align="center">
  <strong>Application GTK 4 / Libadwaita pour Fedora 45 sous GNOME :</strong><br>
  téléchargez et installez thèmes GTK, thèmes GNOME Shell, icônes, curseurs, fonds d'écran et extensions GNOME<br>
  depuis gnome-look.org et extensions.gnome.org, configurez votre bureau, sauvegardez vos réglages et suivez chaque installation.
</p>

<p align="center">
  <a href="https://github.com/nexgen999/PS5-Fedora_Desktop_Themer"><img alt="version" src="https://img.shields.io/badge/version-0.3.1-3584e4?style=flat-square"></a>
  <a href="https://fedoraproject.org/"><img alt="Fedora 45" src="https://img.shields.io/badge/Fedora-45-3c6eb4?style=flat-square"></a>
  <a href="https://www.gtk.org/"><img alt="GTK4 Libadwaita" src="https://img.shields.io/badge/GTK4-Libadwaita-3584e4?style=flat-square"></a>
  <a href="https://www.python.org/"><img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-3776ab?style=flat-square&logo=python&logoColor=white"></a>
  <a href="LICENSE"><img alt="licence MIT" src="https://img.shields.io/badge/licence-MIT-4c9a2a?style=flat-square"></a>
</p>

---

> Le dépôt s'appelle `PS5-Fedora_Desktop_Themer`, mais l'application installée s'appelle **Fedora Theme Studio**.

## Présentation

**Fedora Theme Studio** réunit en une seule fenêtre tout ce qu'il faut pour personnaliser un bureau GNOME sous Fedora 45 :

- **Parcourir** gnome-look.org et extensions.gnome.org : catégories, recherche, tri et pagination, avec les vignettes réelles des thèmes.
- **Installer** en un clic : l'application place chaque élément dans le bon dossier GNOME, affiche la progression et choisit le fichier à télécharger quand plusieurs archives sont proposées.
- **Configurer** directement le thème GTK, le thème GNOME Shell, les icônes, les curseurs, le fond d'écran (fonds locaux, images personnelles et fonds système) et les extensions GNOME.
- **Télécharger plusieurs fichiers** dans une file d'attente avec barres de progression, archives conservées par catégorie et installation automatique en option.
- **Sauvegarder** la configuration complète dans un preset JSON ou une archive ZIP, puis la restaurer plus tard. Un point de restauration automatique permet de revenir en arrière en un clic.
- **Suivre** les opérations dans le terminal intégré et le journal coloré, mettre à jour l'application ou les éléments installés, diagnostiquer l'état du bureau et désinstaller proprement depuis ses options.

## Aperçu de l'application

*(Captures réelles de l'application 0.3.0 pour Installés, Téléchargements, Terminal, État du bureau et À propos ; les autres pages sont des maquettes générées à partir de vraies vignettes gnome-look.org.)*

| Parcourir les thèmes | Fiche détaillée à onglets |
| --- | --- |
| ![Parcourir](docs/screenshots/browse.png) | ![Fiche détaillée](docs/screenshots/detail.png) |

| Configurer : fond d'écran | Configurer : presets et sauvegardes |
| --- | --- |
| ![Fond d'écran](docs/screenshots/config.png) | ![Presets et sauvegardes](docs/screenshots/presets.png) |

| Paramètres de l'application | Éléments installés |
| --- | --- |
| ![Paramètres](docs/screenshots/settings.png) | ![Installés](docs/screenshots/installed.png) |

| Terminal intégré et journal | À propos |
| --- | --- |
| ![Terminal](docs/screenshots/terminal.png) | ![À propos](docs/screenshots/about.png) |

| Téléchargements et archives | État du bureau |
| --- | --- |
| ![Téléchargements](docs/screenshots/downloads.png) | ![État du bureau](docs/screenshots/diagnostics.png) |

## Installation directe (une seule ligne)

Sur Fedora 45, collez cette commande dans un terminal :

```bash
curl -fsSL https://raw.githubusercontent.com/nexgen999/PS5-Fedora_Desktop_Themer/main/install.sh | bash
```

Le script :

1. vérifie les composants Fedora nécessaires et **les installe automatiquement** avec
   `sudo dnf install -y python3-gobject gtk4 libadwaita vte291-gtk4` (mot de passe demandé via
   `pkexec` en session graphique, sinon `sudo`) ;
2. télécharge uniquement l'archive minimale de l'application via une URL fixe
   (`https://github.com/nexgen999/PS5-Fedora_Desktop_Themer/releases/latest/download/fedora-theme-studio-latest.zip`,
   code + données, sans documentation ni dépôt complet), ou clone le dépôt en dernier recours ;
3. installe l'application dans `~/.local/share/fedora-theme-studio/app`, le lanceur
   `~/.local/bin/fedora-theme-studio`, l'entrée de menu, l'icône de l'application et le fichier AppStream.

Lancez ensuite **Fedora Theme Studio** depuis le menu des applications, ou :

```bash
~/.local/bin/fedora-theme-studio
```

### Installation depuis le dépôt

```bash
git clone https://github.com/nexgen999/PS5-Fedora_Desktop_Themer.git
cd PS5-Fedora_Desktop_Themer
./install.sh
```

Options : `./install.sh --skip-deps` (ne pas installer les paquets Fedora) et
`./install.sh --uninstall` (retire l'application, conserve les thèmes installés).

### Installation avec le paquet RPM Fedora

Chaque release fournit aussi un paquet RPM sans architecture (`fedora-theme-studio-<version>.rpm`),
avec les dépendances `python3`, `python3-gobject`, `gtk4`, `libadwaita` et `vte291-gtk4` :

```bash
sudo dnf install https://github.com/nexgen999/PS5-Fedora_Desktop_Themer/releases/latest/download/fedora-theme-studio-latest.rpm
```

Cette URL est fixe : elle pointe toujours vers le RPM de la dernière release. Les fichiers
versionnés (`fedora-theme-studio-<version>.zip` et `fedora-theme-studio-<version>.rpm`)
restent aussi joints à chaque release.

Le paquet installe l'application dans `/usr/share/fedora-theme-studio`, le lanceur
`/usr/bin/fedora-theme-studio`, l'entrée de menu, l'icône et les métadonnées AppStream.
Sur Fedora Silverblue / Kinoite : `rpm-ostree install <fichier.rpm>` puis redémarrez.
La désinstallation se fait avec `sudo dnf remove fedora-theme-studio`.

### URL fixes de la dernière release

| Fichier | URL fixe |
| --- | --- |
| Archive minimale (zip) | `https://github.com/nexgen999/PS5-Fedora_Desktop_Themer/releases/latest/download/fedora-theme-studio-latest.zip` |
| Paquet RPM Fedora | `https://github.com/nexgen999/PS5-Fedora_Desktop_Themer/releases/latest/download/fedora-theme-studio-latest.rpm` |

## Composants requis (installés automatiquement)

| Paquet Fedora | Rôle |
| --- | --- |
| `python3-gobject` | Liaison Python pour GTK (PyGObject) |
| `gtk4` | Boîte à outils graphique GTK 4 |
| `libadwaita` | Widgets GNOME modernes (version 1.5 ou plus récente) |
| `vte291-gtk4` | Terminal VTE (optionnel : un terminal PTY de secours est utilisé s'il manque) |

L'application relance aussi cette vérification à chaque démarrage : si un composant manque, elle
lance `dnf install -y` (via `pkexec` ou `sudo`) puis redémarre automatiquement.

## Fonctionnalités

### Parcourir et installer

- **Deux sources** : gnome-look.org (thèmes GTK, thèmes GNOME Shell, icônes, curseurs, fonds d'écran, extensions) et extensions.gnome.org.
- **Recherche, tri et pagination** : popularité, récents, mieux notés ou A → Z, avec bouton « Charger plus ».
- **Fiche claire à onglets** : onglets **Description** (texte dans un encadré) et **Téléchargement**.
- **Visionneuse d'images** : un clic sur une photo ouvre la galerie avec zoom, réduction, défilement et navigation entre images.
- **Plusieurs fichiers par élément** : quand un thème propose plusieurs archives, une liste déroulante permet de choisir le fichier à installer.
- **Aperçus visuels** : vignettes dans la grille et galerie d'aperçus dans la fiche.
- **Installation automatique** : chaque type va dans le bon dossier GNOME (voir tableau plus bas).
- **Barre de progression** : téléchargement, extraction et copie sont suivis en direct (pourcentage et état coloré).
- **File de téléchargement** : « Ajouter à la file » depuis une fiche, puis page « Téléchargements » pour tout télécharger, suivre chaque barre de progression, réessayer ou installer depuis l'archive conservée. Option « Installer automatiquement après téléchargement ».
- **Archives conservées par catégorie** : chaque archive est rangée dans `~/.local/share/fedora-theme-studio/archives/<catégorie>/` pour réinstaller ou sauvegarder sans retélécharger. Les téléchargements interrompus reprennent là où ils s'étaient arrêtés (HTTP Range + MD5).
- **Installer un fichier local** : bouton « Fichier local… » (Parcourir), menu ☰ ou Paramètres pour installer une archive `.zip`, `.tar*` ou `.tar.zst` déjà sur l'ordinateur ; le type est détecté automatiquement.
- **Mises à jour des éléments installés** : « Vérifier les mises à jour » dans la page Installés (gnome-look.org et extensions.gnome.org), puis « Mettre à jour » sur chaque ligne concernée.
- **Compatibilité GNOME Shell** : la fiche d'un thème Shell ou d'une extension indique si l'élément est compatible avec la version de GNOME Shell installée.

### Installés et configuration du bureau

- **Page « Installés »** : scanne `~/.local/share/themes` (et `~/.themes`), `~/.local/share/icons` (et `~/.icons`), `~/.local/share/backgrounds` et `~/.local/share/gnome-shell/extensions` pour afficher les éléments installés par l'application et ceux déjà présents, marqués « Détecté sur le système ». Filtres par catégorie, bouton « Configurer » et bouton « Ouvrir le dossier ».
- **Page « Configurer »** avec barre latérale :
  - **Thème GTK** : applique le thème GTK 3 et relie `~/.config/gtk-4.0/gtk.css` (+ `assets`) pour les applications GTK 4 / Libadwaita ; « Adwaita (par défaut) » revient au thème d'origine et retire ces fichiers.
  - **Thème GNOME Shell** : active l'extension *User Themes* et applique le thème ; « Défaut (sans thème Shell) » revient au thème d'origine.
  - **Icônes** et **Curseurs de souris** : appliqués avec `gsettings`.
  - **Fond d'écran** : trois sources (**Mes fonds**, **Mes images**, **Système**), vignettes, aperçu et six modes d'adaptation à l'écran (Zoom, Mise à l'échelle, Étiré, Centré, Étendu sur les écrans, Mosaïque).
  - **Extensions GNOME** : activation et désactivation par interrupteur.
- **Désinstallation / suppression** : depuis la fiche d'un élément ou depuis la page « Installés » (éléments installés par l'application ou détectés sur le système). Recherche texte, cases à cocher, « Tout sélectionner » et « Supprimer la sélection » ; les éléments détectés sur le système sont envoyés à la corbeille.
- **Recherche dans Configurer** : champ de filtre dans chaque catégorie (thèmes GTK et Shell, icônes, curseurs).
- **Page « État du bureau »** : vérifie le système (dont Silverblue/Kinoite), GNOME Shell, `gsettings`, `gnome-extensions`, l'extension *User Themes*, VTE, le thème GTK 4, les éléments installés et les archives conservées.

### Presets et sauvegardes

- **Enregistrer le preset actuel** : capture les réglages GNOME (thèmes, icônes, curseurs, fond d'écran, options, polices), les extensions activées et les réglages de l'application.
- **Exporter en JSON** : un simple fichier JSON, sans les fichiers des thèmes.
- **Sauvegarde complète en ZIP** : archive avec le preset et tous les fichiers installés (thèmes, icônes, curseurs, fonds d'écran, extensions).
- **Importer un fichier `.json` ou `.zip`** : applique un preset exporté ou restaure une sauvegarde complète en recopiant les fichiers manquants.
- **Revenir en arrière (dernier état)** : un point de restauration automatique est créé avant chaque modification (thème, fond d'écran, polices, extension, preset, import, fichier local). Les 5 derniers sont conservés dans `~/.config/fedora-theme-studio/auto-presets/` et l'option se règle dans les Paramètres.

### Application

- **Langue** : français ou anglais, changement immédiat depuis les Paramètres (l'application redémarre pour appliquer).
- **Paramètres de l'application** (menu ☰ → Paramètres, ou Configurer → Paramètres) :
  - fiches en pleine page dans la fenêtre (avec bouton Retour) ou en popup ;
  - affichage des boutons Réduire et Maximiser, position gauche ou droite des boutons de la barre de titre ;
  - choix de la famille et de la taille des polices GNOME (interface, documents, chasse fixe, barres de titre), avec « Appliquer les polices » et « Polices par défaut ».
- **Désinstallation propre** : bouton « Désinstaller… » dans les Paramètres et entrée « Désinstaller l'application… » dans le menu ☰. Après confirmation, l'application retire son dossier, son lanceur, son icône, ses métadonnées, son cache et, en option, ses presets et réglages. Les thèmes et réglages GNOME installés sont conservés.
- **Terminal et journal** : terminal VTE (ou secours PTY) relançable et effaçable, couleurs sombres, panneau redimensionnable ; journal coloré par niveau (erreurs, succès, avertissements, commandes), filtre texte, copie dans le presse-papiers et limite de 3000 lignes.
- **Paramètres** : section « Téléchargements, archives et restauration » (points de restauration automatiques, installation automatique après téléchargement, installation d'un fichier local).
- **Systèmes immuables** : détection de Fedora Silverblue / Kinoite ; les composants sont installés avec `rpm-ostree install --idempotent --allow-inactive`, puis un redémarrage est demandé.
- **Journal des modifications et À propos** : consultables dans la fenêtre principale avec un bouton Retour, depuis le menu.
- **Mises à jour automatiques** : l'application interroge GitHub Releases au démarrage et toutes les 6 heures, télécharge uniquement l'archive minimale, remplace sa copie installée puis redémarre. Le menu permet aussi de lancer une recherche manuelle (Ctrl+U) ou de désactiver les mises à jour et le redémarrage automatiques.

## Dossiers d'installation

| Catégorie | Dossier cible |
| --- | --- |
| Thèmes GTK (GTK 3 / GTK 4) | `~/.local/share/themes/<nom>/` |
| Thèmes GNOME Shell | `~/.local/share/themes/<nom>/` |
| Icônes | `~/.local/share/icons/<nom>/` |
| Curseurs de souris | `~/.local/share/icons/<nom>/` |
| Fonds d'écran | `~/.local/share/backgrounds/<nom>/` |
| Extensions GNOME Shell | `~/.local/share/gnome-shell/extensions/<uuid>/` |

Les chemins exacts installés sont enregistrés dans `~/.config/fedora-theme-studio/installed.json`,
ce qui permet une désinstallation propre et sûre. Les archives téléchargées sont conservées par catégorie
dans `~/.local/share/fedora-theme-studio/archives/<catégorie>/`. Les aperçus, archives temporaires,
la file de téléchargement (`queue.json`) et le cache de mise à jour (`update-check.json`) sont dans
`~/.config/fedora-theme-studio/` et `~/.cache/fedora-theme-studio/`.

Après l'installation d'un thème GNOME Shell, activez-le avec l'extension *User Themes* de GNOME.
Après l'installation d'une extension, déconnectez-vous puis reconnectez-vous si GNOME ne la détecte pas.

## Mises à jour automatiques

1. Au démarrage (et toutes les 6 heures), l'application interroge
   `https://api.github.com/repos/nexgen999/PS5-Fedora_Desktop_Themer/releases/latest`.
   Le résultat est mis en cache 10 minutes ; en cas de limite de l'API GitHub, l'application
   lit le flux Atom des releases. La recherche manuelle (Ctrl+U) ignore le cache.
2. Si la version de la release est plus récente que la version locale, elle télécharge **uniquement**
   l'archive `fedora-theme-studio-<version>.zip` publiée en pièce jointe de la release.
   Cette archive contient seulement `src/`, `bin/`, `data/` et `CHANGELOG.md` — pas la documentation,
   pas les tests, pas le dépôt complet.
   Si aucune release n'est publiée, l'application vérifie les étiquettes GitHub puis la version
   de la branche `main` (`src/fedora_theme_studio/__init__.py`) et télécharge l'archive
   correspondante (étiquette ou branche `main`).
3. L'archive est extraite dans un dossier temporaire, validée, puis échangée avec le dossier de
   l'application installée (`~/.local/share/fedora-theme-studio/app`).
4. L'application se relance automatiquement avec `os.execv` sur la nouvelle version.

**Installation par paquet RPM** (`/usr/share/fedora-theme-studio`) : l'auto-update ne remplace
pas les fichiers système elle-même. Elle télécharge la pièce jointe RPM de la release
(`fedora-theme-studio-<version>.rpm`, ou à défaut `fedora-theme-studio-latest.rpm`), puis
l'installe avec `pkexec dnf install -y <fichier.rpm>` (autorisation demandée), ou avec
`pkexec rpm-ostree install --idempotent --allow-inactive <fichier.rpm>` sur Silverblue / Kinoite.
Avec `dnf`, l'application redémarre ensuite sur la nouvelle version ; avec `rpm-ostree`, un
redémarrage du système est demandé. Le paquet peut aussi être mis à jour à la main avec
`sudo dnf upgrade fedora-theme-studio`.

Le menu principal permet de désactiver les mises à jour automatiques, de désactiver le redémarrage
automatique, ou de lancer une recherche manuelle. Si la release ne contient pas l'archive minimale,
l'application le signale et ne télécharge pas les sources complètes.

### Publier une nouvelle version (mainteneur)

Le principe : un tag `vX.Y.Z` poussé déclenche le workflow GitHub Actions « Release »,
qui construit le zip minimal et le paquet RPM `fedora-theme-studio-X.Y.Z.rpm`, puis crée la
release avec les deux fichiers. L'application la trouve ensuite avec `check_for_update`.

```bash
# 1. Préparer la version
#    - __version__ dans src/fedora_theme_studio/__init__.py
#    - CHANGELOG.md et data/io.github.nexgen999.FedoraThemeStudio.metainfo.xml
#    - README / INSTRUCTION si besoin (dont le nom du RPM dans la commande dnf)
#    - packaging/fedora-theme-studio.spec est une version modèle : rien à changer
#      (la version est substituée par le workflow)

# 2. Vérifier, committer et pousser sur main
python3 -m compileall -q src tests
python3 -m unittest discover -s tests
git add -A && git commit -m "Version X.Y.Z"
git push origin main

# 3. Pousser le tag (déclenche le workflow « Release »)
git tag -a vX.Y.Z -m "Fedora Theme Studio X.Y.Z"
git push origin vX.Y.Z

# 4. Attendre 1 à 2 min, puis vérifier la release et son zip
curl -s https://api.github.com/repos/nexgen999/PS5-Fedora_Desktop_Themer/releases/latest \
  | python3 -c "import json,sys; d=json.load(sys.stdin); print(d['tag_name'], [(a['name'], a['size']) for a in d['assets']])"

# 5. Vérifier que l'application voit la mise à jour (remplacer 0.3.0 par la version précédente)
PYTHONPATH=src python3 -c "from fedora_theme_studio import updater; print(updater.check_for_update(current='0.3.0', use_cache=False))"
```

Résultat attendu : à l'étape 4, `vX.Y.Z` avec les quatre pièces jointes `fedora-theme-studio-X.Y.Z.zip`,
`fedora-theme-studio-X.Y.Z.rpm`, `fedora-theme-studio-latest.zip` et `fedora-theme-studio-latest.rpm` ;
à l'étape 5, `ReleaseInfo(version='X.Y.Z', tag='vX.Y.Z', ...)` avec l'URL
`.../releases/download/vX.Y.Z/fedora-theme-studio-X.Y.Z.zip` et les champs `rpm_url` / `rpm_name`
renseignés pour le paquet RPM.

Les pièces jointes `fedora-theme-studio-latest.zip` et `fedora-theme-studio-latest.rpm` donnent
des URL fixes pour le README et `install.sh` :

```
https://github.com/nexgen999/PS5-Fedora_Desktop_Themer/releases/latest/download/fedora-theme-studio-latest.zip
https://github.com/nexgen999/PS5-Fedora_Desktop_Themer/releases/latest/download/fedora-theme-studio-latest.rpm
```

- Le workflow peut aussi être relancé depuis l'onglet **Actions** du dépôt.
- Sans tag poussé (pas de release), l'application se rabat sur la branche `main` :
  la mise à jour marche quand même, mais avec l'archive complète du dépôt.
- Si le tag est poussé depuis un ordinateur sans accès GitHub configuré, créez la release
  dans l'interface GitHub (Releases → Draft a new release → tag `vX.Y.Z`) : le workflow
  ajoute l'archive automatiquement. Avec Freebuff, demandez simplement « publie la release ».
- Ne jamais publier une release avec uniquement « Source code » : le zip
  `fedora-theme-studio-X.Y.Z.zip` doit être joint.

## Utilisation

- **Parcourir** : choisissez une catégorie, filtrez avec la recherche, triez, puis cliquez sur une carte.
- **Fiche d'un élément** : s'ouvre en pleine page dans la fenêtre (bouton Retour) ou en popup selon les paramètres ; aperçus, description, métadonnées, boutons **Installer** et **Désinstaller** avec barre de progression.
- **Installés** : filtrez par catégorie, ouvrez le dossier d'un élément, configurez-le ou supprimez-le.
- **Configurer** : choisissez une section dans la barre latérale, sélectionnez un élément puis appliquez-le ; pour le fond d'écran, choisissez la source, l'image et le mode d'adaptation. Enregistrez ou restaurez vos presets dans « Presets et sauvegardes ».
- **Terminal** : shell intégré et journal des opérations (téléchargements, installations, applications de réglages, erreurs, mises à jour).
- **Menu (☰)** : mises à jour, paramètres, journal des modifications, à propos, désinstallation propre, quitter.

Voir [INSTRUCTION.md](INSTRUCTION.md) pour le guide détaillé.

## Développement

```bash
# Lancer sans installer
PYTHONPATH=src python3 -m fedora_theme_studio

# Tests du backend (sans GTK)
python3 -m unittest discover -s tests

# Vérification de syntaxe
python3 -m compileall -q src

# Régénérer les maquettes HTML des pages non capturées (Parcourir, Fiche, Fond d'écran, Presets, Paramètres)
python3 docs/mockup/build_mockups.py /tmp/mockup
```

Structure du projet :

```
bin/fedora-theme-studio        lanceur shell
src/fedora_theme_studio/       code Python (API OCS/EGO, installeur, scanner des thèmes, réglages GNOME, presets, dépendances, mises à jour, UI GTK4/Adw)
data/                          fichier .desktop, AppStream, icône PNG/SVG
docs/screenshots/              captures d'écran du README (captures réelles 0.3.0 + maquettes HTML pour les autres pages)
docs/mockup/                   générateur HTML des maquettes
tests/                         tests unitaires du backend
install.sh                     installeur local (~/.local) avec installation auto des dépendances
packaging/fedora-theme-studio.spec  spécification RPM Fedora (noarch, dépendances GTK 4, Libadwaita, VTE)
.github/workflows/release.yml  construction de l'archive minimale et du RPM, publication de la release
```

## Licence

MIT.
