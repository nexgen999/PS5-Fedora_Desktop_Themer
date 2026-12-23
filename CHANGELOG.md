# Journal des modifications

Toutes les versions notables de Fedora Theme Studio sont listées ici.
Le format suit [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) et respecte le [versionnage sémantique](https://semver.org/lang/fr/).

## [0.3.1] - 2026-12-23

### Ajouté
- **Paquet RPM Fedora** : le workflow de release construit aussi `fedora-theme-studio-<version>.rpm` (paquet sans architecture, dépendances `python3`, `python3-gobject`, `gtk4`, `libadwaita`, `vte291-gtk4`, spécification `packaging/fedora-theme-studio.spec`) et le joint à la release. Installation avec `sudo dnf install <fichier.rpm>` (ou `rpm-ostree install` sur Silverblue / Kinoite).
- **URL fixes pour la dernière version** : chaque release contient aussi `fedora-theme-studio-latest.zip` et `fedora-theme-studio-latest.rpm`, accessibles via `.../releases/latest/download/<nom>` ; le README et `install.sh` les utilisent.
- **Mise à jour automatique du paquet RPM** : si l'application est installée par RPM (`/usr/share/fedora-theme-studio`), l'auto-update télécharge la pièce jointe RPM de la release (`rpm_url`, `rpm_name`, `rpm_size`) et l'installe avec `pkexec dnf install -y` (ou `pkexec rpm-ostree install` sur Silverblue / Kinoite, avec redémarrage demandé) au lieu de remplacer ses fichiers elle-même.
- **Documentation** : procédure simple de publication d'une version (tag `vX.Y.Z`, workflow GitHub « Release », vérification de la release et de `check_for_update`) dans README et INSTRUCTION.

### Corrigé
- Test du repli sur la branche `main` rendu indépendant du réseau (il échouait dès qu'une vraie étiquette existait sur GitHub).

## [0.3.0] - 2026-12-23

### Ajouté
- **Gestionnaire de téléchargements** : nouvelle page « Téléchargements » avec file d'attente enregistrée, barres de progression visuelles (pourcentage, état coloré), boutons « Tout télécharger », « Installer les téléchargés », « Réessayer » et « Retirer de la file ». Depuis la fiche d'un élément, « Ajouter à la file » permet de préparer plusieurs téléchargements puis de les lancer tous ensemble. Option « Installer automatiquement après téléchargement ».
- **Archives conservées par catégorie** : chaque archive téléchargée est rangée dans `~/.local/share/fedora-theme-studio/archives/<catégorie>/`. Elle sert à installer sans retélécharger, à réinstaller ou à sauvegarder. La page Téléchargements liste les archives conservées et permet d'ouvrir leur dossier.
- **Reprise des téléchargements interrompus** : le fichier `.part` est repris avec une requête HTTP `Range` et son empreinte MD5 est vérifiée.
- **Retour en arrière en un clic** : avant chaque modification (thème, fond d'écran, polices, extension, preset, import, installation locale), l'application crée un point de restauration automatique (5 conservés dans `~/.config/fedora-theme-studio/auto-presets/`). Presets et sauvegardes → « Revenir en arrière (dernier état) ». Option activable dans les Paramètres.
- **Thème GTK 4 / Libadwaita réel** : appliquer un thème GTK écrit `~/.config/gtk-4.0/gtk.css` (import du thème) et relie `~/.config/gtk-4.0/assets`, pour que les applications GTK 4 / Libadwaita suivent le thème choisi. Retour à Adwaita : les fichiers de l'application sont retirés.
- **Mises à jour des éléments installés** : bouton « Vérifier les mises à jour » dans la page « Installés » (comparaison avec gnome-look.org et extensions.gnome.org, version ou empreinte MD5), badge et bouton « Mettre à jour » sur chaque ligne concernée.
- **Installer un fichier local** : bouton « Fichier local… » dans Parcourir, entrée du menu ☰ et des Paramètres. Détecte le type d'archive (thème, Shell, icônes, curseurs, fond d'écran, extension), la copie dans les archives par catégorie puis l'installe.
- **Compatibilité GNOME Shell** : la fiche d'un thème Shell ou d'une extension indique si l'élément est compatible avec la version de GNOME Shell installée.
- **Page « État du bureau »** (Configurer) : vérifie le système (dont Silverblue/Kinoite), la version de GNOME Shell, `gsettings`, `gnome-extensions`, l'extension *User Themes*, VTE, le thème GTK 4, les éléments installés, les archives conservées et le dossier de l'application.
- **Recherche dans « Installés » et « Configurer »** : filtre texte dans la page Installés et dans chaque catégorie de Configurer.
- **Actions groupées dans « Installés »** : cases à cocher, « Tout sélectionner » et « Supprimer la sélection ». Les éléments détectés sur le système sont envoyés à la corbeille (`gio trash`) avant suppression définitive.
- **Fedora Silverblue / Kinoite** : détection du système immuable et installation des composants avec `rpm-ostree install --idempotent --allow-inactive`, avec message de redémarrage.
- **Mises à jour de l'application plus fiables** : cache de vérification (10 minutes, `~/.cache/fedora-theme-studio/update-check.json`), repli sur le flux Atom GitHub quand l'API est limitée, et recherche manuelle qui ignore le cache.

### Modifié
- **Terminal et journal** : journal coloré par niveau (erreurs, succès, avertissements, commandes), filtre texte, copie du journal, limite de 3000 lignes, défilement intelligent. Terminal relancable (« Relancer le shell »), écran effaçable, couleurs sombres, panneau redimensionnable entre journal et terminal.
- **Téléchargement direct depuis une fiche** : barre de progression visuelle avec pourcentage et archive conservée par catégorie.
- **Paramètres** : section « Téléchargements, archives et restauration » (points de restauration automatiques, installation automatique, fichier local).
- **Logo de la page À propos réduit de moitié** (64 px au lieu de 128 px).
- **En-tête** : les onglets s'adaptent à la largeur (icônes seules si nécessaire) pour ne plus couper « Terminal ».
- **Taille des archives** : les petits fichiers affichent leur taille en octets (au lieu de « taille inconnue »).
- **Barres de progression** : texte d'état lisible et coloré (vert pour installé, rouge pour erreur).
- **Captures d'écran** : vraies captures de l'application 0.3.0 pour Installés, Téléchargements, Terminal, État du bureau et À propos.

## [0.2.1] - 2026-12-22

### Modifié
- **Nouvelle icône par défaut** : l'application utilise désormais l'icône « Theme » de icon-icons.com (arc de cercles multicolores et mot « theme ») pour le dépôt, le lanceur et la page À propos. L'icône est installée dans `hicolor/256x256/apps` et `hicolor/scalable/apps`.

## [0.2.0] - 2026-12-22

### Ajouté
- **Désinstallation propre** : bouton « Désinstaller… » dans les Paramètres de l'application et entrée « Désinstaller l'application… » dans le menu principal. Une confirmation est demandée. L'application retire son dossier, son lanceur, son icône, ses métadonnées de menu, son cache et, en option, ses presets et réglages. Les thèmes, icônes, curseurs, fonds d'écran et extensions installés sont conservés. L'application se ferme après la désinstallation.

## [0.1.9] - 2026-12-22

### Modifié
- **Icône de l'application** : l'icône du dépôt, du lanceur (fichier SVG installé dans `hicolor/scalable/apps`) et de la page À propos utilise le même visuel que l'icône « Theme » de icon-icons.com (palette et pinceau sur fond bleu). Le fichier SVG contient désormais ce visuel, au lieu de l'ancien dessin.

## [0.1.8] - 2026-12-22

### Ajouté
- **Fonds d'écran : trois sources** dans Configurer → Fond d'écran : **Mes fonds** (`~/.local/share/backgrounds`), **Mes images** (dossier Images de l'utilisateur, `XDG_PICTURES_DIR`, sinon `~/Images` ou `~/Pictures`) et **Système** (`/usr/share/backgrounds`, `/usr/share/wallpapers`, `/usr/local/share/backgrounds`). Chaque source affiche son nombre d'images.
- **Adaptation de l'image à l'écran** : liste déroulante des modes GNOME (`picture-options`) : Zoom (remplir l'écran), Mise à l'échelle, Étiré, Centré, Étendu sur les écrans, Mosaïque. Le mode est appliqué avec le fond d'écran et enregistré dans les presets.
- **Langue de l'application** : français et anglais, choix dans Configurer → Paramètres → Langue. L'application propose de redémarrer pour appliquer la langue. La langue est enregistrée dans la configuration et dans les presets.

### Modifié
- Page **Installés** : la barre horizontale de catégories est remplacée par une **barre latérale** à gauche (Tout, Thème GTK, Thème GNOME Shell, Icônes, Curseurs, Fond d'écran, Extension GNOME) avec le nombre d'éléments par catégorie.

## [0.1.7] - 2026-12-22

### Ajouté
- **Presets et sauvegardes** (nouvelle entrée dans Configurer) :
  - **Enregistrer le preset actuel** : capture le thème GTK et GNOME Shell, les icônes, les curseurs, le fond d'écran, les polices, les extensions activées et les réglages de l'application.
  - **Appliquer** un preset enregistré, l'**exporter en JSON** ou le **supprimer**.
  - **Sauvegarder le thème complet (.zip)** : archive ZIP avec le preset et tous les fichiers des éléments installés (thèmes, icônes, curseurs, fonds d'écran, extensions).
  - **Importer un fichier (.json ou .zip)** : applique un preset exporté, ou restaure une sauvegarde complète en recopiant les fichiers et en réappliquant les réglages.
  - Fichiers des presets enregistrés dans `~/.config/fedora-theme-studio/presets/`.

### Modifié
- Page **Installés** : la barre de filtres affiche maintenant une puce par catégorie (**Tout**, **Thème GTK**, **Thème GNOME Shell**, **Icônes**, **Curseurs**, **Fond d'écran**, **Extension GNOME**) avec le nombre d'éléments, aux couleurs du thème (puce active en couleur d'accentuation).

## [0.1.6] - 2026-12-22

### Ajouté
- Bouton **Ouvrir le dossier** dans la page Configurer : il ouvre le dossier GNOME de la catégorie en cours (thèmes, icônes, curseurs, fonds d'écran ou extensions). Le bouton est masqué pour les Paramètres.
- Bouton **Ouvrir le dossier** sur chaque élément de la page Installés.

### Modifié
- Page **Configurer** allégée : l'aperçu vide en bas de la liste des thèmes, icônes et curseurs est supprimé. En-tête, badge « Actuel », lignes de la liste et barre « Appliquer » restylés.
- Page **Installés** refaite : en-tête avec compteurs, filtres **Tout / Application / Système**, groupes par catégorie avec icône et nombre d'éléments, lignes avec badge Application ou Système et boutons Ouvrir le dossier, Configurer et Supprimer.

## [0.1.5] - 2026-12-22

### Ajouté
- Fiche d'un élément réorganisée avec deux **onglets** : **Description** (résumé et texte dans un encadré) et **Téléchargement** (choix du fichier dans un encadré).
- **Visionneuse d'aperçu** : un clic sur la photo principale de la fiche l'ouvre en grand. On peut zoomer et réduire (boutons + / −, Ctrl + molette, touches + / −), ajuster à la fenêtre (bouton du pourcentage ou touche 0), faire défiler et déplacer l'image (glisser, barres de défilement, molette), et passer d'une image à l'autre (boutons précédent/suivant ou flèches du clavier).
- Repère de zoom sur la photo principale de la fiche.

## [0.1.4] - 2026-12-22

### Ajouté
- Choix du **fichier à télécharger** dans la fiche d'un élément lorsqu'il existe plusieurs variantes (ex. Tela-icon-theme et ses 10 archives) : liste déroulante avec nom, taille, version et mention « payant », détail du fichier choisi. L'installation utilise le fichier sélectionné.
- Nouvelle catégorie **Extensions GNOME (extensions.gnome.org)** : parcours, recherche, tri, aperçus et fiche des extensions officielles depuis extensions.gnome.org, avec téléchargement de la version compatible avec votre version de GNOME Shell et installation dans `~/.local/share/gnome-shell/extensions/<uuid>/`.
- Le champ de recherche indique le site interrogé (`gnome-look.org` ou `extensions.gnome.org`).

### Corrigé
- Installation des archives d'extension dont le fichier `metadata.json` est à la racine du `.zip` (format utilisé par extensions.gnome.org).

## [0.1.3] - 2026-12-22

### Ajouté
- Catégorie **Paramètres** dans la page « Configurer » (et entrée « Paramètres » dans le menu principal, raccourci `Ctrl+,`) :
  - **Affichage des fiches** : ouvrir les fiches d'éléments dans la fenêtre principale (par défaut) ou en popup ;
  - **Barre de titre** : afficher ou masquer les boutons Réduire et Maximiser, et placer les boutons à gauche ou à droite (`gtk-decoration-layout`) ;
  - **Polices d'écriture** : choix de la police et de sa taille pour l'interface, les documents, la chasse fixe (terminal) et les barres de titre, avec « Appliquer les polices » (`gsettings`) et « Polices par défaut ».

### Modifié
- Page « Parcourir » : la fiche détaillée d'un élément s'ouvre maintenant en pleine page dans la fenêtre principale, avec un bouton **Retour** (le mode popup reste disponible dans les paramètres).

## [0.1.2] - 2026-12-22

### Modifié
- Page « Configurer » repensée : barre latérale à gauche avec une entrée par catégorie (Thème GTK, Thème GNOME Shell, Icônes, Curseurs de souris, Fond d'écran, Extensions GNOME) ; à droite, la liste défilante des éléments avec vignettes et badge « Actuel », et en dessous un grand aperçu de l'élément sélectionné.
- Le **journal des modifications** et **À propos** s'affichent maintenant dans la fenêtre principale, avec un bouton **Retour** en haut à gauche.
- En-tête : ajout d'une icône de mise à jour (clic pour rechercher ou installer une mise à jour ; elle s'illumine quand une mise à jour est disponible) et affichage de la version de l'application (`v0.1.2`).

### Corrigé
- Le texte du changelog affiche correctement le gras, l'italique et le code au lieu des astérisques.

## [0.1.1] - 2026-12-22

### Ajouté
- Choix par défaut toujours proposés dans la page « Configurer » : **Adwaita (par défaut)**, Adwaita-dark, HighContrast (thème GTK), **Défaut (sans thème Shell)** (désactive *User Themes*), Adwaita / hicolor (icônes) et Adwaita (curseurs).
- Fenêtre séparée pour le **journal des modifications** et fenêtre séparée pour **À propos** (au lieu de boîtes de dialogue superposées).

### Corrigé
- Thèmes GTK et GNOME Shell : un thème GNOME Shell n'est plus listé comme thème GTK (détection par dossiers `gtk-2.0`/`gtk-3.0`/`gtk-4.0` uniquement) ; le type est maintenant rappelé dans chaque ligne de la page « Installés ».
- Installation des thèmes GNOME Shell : les archives `.zip` contenant des liens symboliques internes (ex. Flat Remix GNOME) sont acceptées ; un thème Shell à la racine de l'archive est reconnu ; le thème Shell est proposé dans la page « Configurer » avec son propre aperçu.
- Recherche de mises à jour : si aucune release GitHub n'est publiée, l'application vérifie les étiquettes puis la version de la branche `main` et télécharge l'archive correspondante ; une release sans archive jointe utilise l'archive de son étiquette.

## [0.1.0] - 2026-12-22

### Ajouté
- Détection automatique des thèmes, icônes, curseurs, fonds d'écran et extensions déjà installés (`~/.local/share/themes`, `~/.themes`, `~/.local/share/icons`, `~/.icons`, `~/.local/share/backgrounds`, `~/.local/share/gnome-shell/extensions`) dans la page « Installés », avec mention « Détecté sur le système » et suppression possible.
- Page « Configurer » : sélection et application d'un thème GTK (`gsettings gtk-theme` + `color-scheme`), d'un thème GNOME Shell (extension *User Themes*), d'icônes, de curseurs et d'un fond d'écran (vignettes cliquables), avec affichage des réglages actuels et aperçu visuel.
- Activation / désactivation des extensions GNOME Shell depuis la page « Configurer » (`gnome-extensions enable/disable`).
- Bouton « Configurer » dans la fiche d'un élément et dans chaque ligne de la page « Installés ».
- Installation automatique des composants Fedora manquants (`python3-gobject`, `gtk4`, `libadwaita`, `vte291-gtk4`) avec `dnf` via `pkexec` ou `sudo`, au démarrage de l'application et dans `install.sh`, puis relance automatique.
- Installation directe en une ligne depuis GitHub : `curl -fsSL https://raw.githubusercontent.com/nexgen999/PS5-Fedora_Desktop_Themer/main/install.sh | bash`.
- Icône d'éditeur de thème (palette, pinceau et fenêtre GNOME) en PNG 512×512 et SVG.
- Maquettes de l'interface avec de vraies vignettes gnome-look.org (`docs/screenshots/`) et générateur HTML (`docs/mockup/build_mockups.py`), intégrées au README.
- Navigateur gnome-look.org (API OCS) avec catégories : thèmes GTK, thèmes GNOME Shell, icônes, curseurs de souris, fonds d'écran et extensions GNOME.
- Recherche, tri (popularité, récents, mieux notés, A → Z) et pagination automatique.
- Aperçu visuel : vignettes dans la grille et galerie d'images dans la fiche détaillée.
- Installation automatique dans les bons dossiers GNOME (`~/.local/share/themes`, `icons`, `backgrounds`, `gnome-shell/extensions`).
- Barre de progression en temps réel pour chaque installation (téléchargement, extraction, copie).
- Page « Installés » avec détails, date, nombre de fichiers et désinstallation de chaque élément.
- Terminal intégré (VTE si disponible, sinon terminal PTY de secours) avec journal des opérations.
- Mises à jour automatiques depuis GitHub Releases : téléchargement de l'archive minimale de l'application uniquement, remplacement atomique et redémarrage automatique.
- Bandeau de mise à jour avec progression et bouton « Réessayer » en cas d'échec.
- Menu principal : recherche de mises à jour, activation/désactivation des mises à jour automatiques et du redémarrage automatique, journal des modifications, à propos.
- Journal des modifications consultable dans l'application.
- Entrée de menu `.desktop`, appstream metainfo, icône et installeur local `install.sh`.
- Workflow GitHub Actions qui construit l'archive minimale `fedora-theme-studio-<version>.zip` (code + données uniquement, sans documentation ni tests).
- Tests unitaires du backend (installation, désinstallation, sécurité des archives, dépendances, mises à jour).

### Corrigé
- Démarrage : remplacement de `set_application_name()` (inexistant sur `Adw.Application`) par `GLib.set_application_name()`.
- Terminal VTE : appel `spawn_async()` corrigé pour l'API VTE 3.91 (arguments `pty_flags`, `cwd`, `argv`, `envv`, `spawn_flags`, `child_setup`, `child_setup_data`, `timeout`, `cancellable`, `callback`, `user_data`).
- `run_async()` : capture correcte de l'exception dans le rappel d'erreur (plus de `NameError`).
- Dialogue « À propos » : conversion du changelog au balisage XML accepté par `Adw.AboutDialog` (`<p>`, `<ul>`, `<li>`).
- Indicateurs de chargement remplacés par `Gtk.Spinner` (compatibles libadwaita 1.5) avec `start()`/`stop()`.
- Suppression du bouton de fermeture en double dans les dialogues et d'une propriété CSS invalide (`overflow`).
- Arrêt propre de `install.sh` (trap de nettoyage) et icône PNG installée dans `hicolor/512x512/apps`.
