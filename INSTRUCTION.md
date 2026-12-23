# Guide d'utilisation — Fedora Theme Studio 0.3.0

Ce document explique comment installer, utiliser et mettre à jour Fedora Theme Studio sur Fedora 45 avec GNOME.

## 1. Installer les dépendances (automatique)

L'installateur s'en charge seul sur Fedora : il détecte les composants manquants et lance
`sudo dnf install -y python3-gobject gtk4 libadwaita vte291-gtk4` (via `pkexec` en session graphique).
L'application refait cette vérification à chaque démarrage et relance automatiquement après l'installation.

Pour les installer manuellement :

```bash
sudo dnf install python3-gobject gtk4 libadwaita vte291-gtk4
```

- `python3-gobject` : liaison Python pour GTK.
- `gtk4` : boîte à outils graphique.
- `libadwaita` : widgets GNOME modernes (version 1.5 ou plus récente requise).
- `vte291-gtk4` : terminal VTE (optionnel ; un terminal de secours est utilisé s'il est absent).

## 2. Installer l'application

### Option A — une seule ligne (recommandé)

```bash
curl -fsSL https://raw.githubusercontent.com/nexgen999/PS5-Fedora_Desktop_Themer/main/install.sh | bash
```

### Option B — depuis le dépôt

```bash
git clone https://github.com/nexgen999/PS5-Fedora_Desktop_Themer.git
cd PS5-Fedora_Desktop_Themer
./install.sh
```

L'application est copiée dans `~/.local/share/fedora-theme-studio/app`. Le lanceur est créé dans
`~/.local/bin/fedora-theme-studio` et une entrée « Fedora Theme Studio » apparaît dans le menu des applications.

Options : `./install.sh --skip-deps` (ne pas installer les paquets Fedora) et
`./install.sh --uninstall` (retire l'application sans toucher aux thèmes installés).

## 3. Parcourir et installer un élément

1. Ouvrez l'onglet **Parcourir**.
2. Choisissez une catégorie dans la liste déroulante :
   - **Thèmes GTK** : thèmes GTK 3 et GTK 4.
   - **Thèmes GNOME Shell** : barre supérieure et aperçu des activités.
   - **Icônes** : jeux d'icônes complets.
   - **Curseurs de souris** : curseurs X11.
   - **Fonds d'écran** : images de fond.
   - **Extensions GNOME** : extensions GNOME Shell.
3. Optionnel : tapez un texte dans la barre de recherche et choisissez le tri (popularité, récents, mieux notés, A → Z).
4. Cliquez sur une carte pour ouvrir la fiche : aperçus visuels (vignettes cliquables), description, auteur, taille, téléchargements.
5. Cliquez sur **Installer**. La barre de progression suit le téléchargement, l'extraction et la copie dans le bon dossier.
6. Une fois terminé, la fiche indique le chemin installé. Le badge « Installé » apparaît sur la carte.

## 4. Désinstaller un élément

- Depuis la fiche d'un élément installé : bouton **Désinstaller** (confirmation demandée).
- Depuis l'onglet **Installés** : bouton corbeille à droite de chaque ligne (confirmation demandée).

Seuls les fichiers enregistrés par l'application sont supprimés. Le manifeste se trouve dans
`~/.config/fedora-theme-studio/installed.json`.

## 5. Configurer le bureau et retrouver les éléments déjà installés

La page **Installés** scanne automatiquement :

- `~/.local/share/themes` et `~/.themes` (thèmes GTK et GNOME Shell) ;
- `~/.local/share/icons` et `~/.icons` (icônes et curseurs) ;
- `~/.local/share/backgrounds` (fonds d'écran) ;
- `~/.local/share/gnome-shell/extensions` (extensions GNOME).

Les éléments installés par l'application sont marqués « Installé le … », les autres « Détecté sur le système ».
Chaque ligne propose **Configurer** (icône engrenage) et **Supprimer** (corbeille, avec confirmation).

Dans **Configurer → Fond d'écran**, choisissez la source (**Mes fonds**, **Mes images** pour le dossier Images de l'utilisateur, ou
**Système** pour les fonds fournis par Fedora), cliquez sur une image, choisissez le mode d'adaptation à l'écran (Zoom, Mise à
l'échelle, Étiré, Centré, Étendu, Mosaïque) puis sur **Appliquer le fond d'écran**.

La langue de l'application se règle dans **Configurer → Paramètres → Langue** (Français ou English). L'application redémarre pour
appliquer le changement.

La section **Presets et sauvegardes** de Configurer permet d'enregistrer la configuration complète (thème GTK et GNOME Shell,
icônes, curseurs, fond d'écran, polices, extensions activées, réglages de l'application), de l'appliquer, de l'exporter en JSON,
de la sauvegarder en ZIP avec tous les fichiers des éléments installés, ou d'importer un preset JSON ou une sauvegarde ZIP.

Le bouton **Ouvrir le dossier** de la barre latérale de **Configurer** ouvre le dossier GNOME de la catégorie en cours
(~/.local/share/themes, icons, backgrounds ou gnome-shell/extensions).

La page **Configurer** permet de choisir et d'appliquer directement à GNOME :

- **Thème GTK** : `gsettings set org.gnome.desktop.interface gtk-theme …` et `color-scheme` (sombre/clair selon le nom) ; choisissez « Adwaita (par défaut) » pour revenir au thème d'origine ;
- **Thème GNOME Shell** : active l'extension *User Themes* puis `gsettings set org.gnome.shell.extensions.user-theme name …` ; choisissez « Défaut (sans thème Shell) » pour désactiver *User Themes* et revenir au thème d'origine ;
- **Icônes** : `gsettings set org.gnome.desktop.interface icon-theme …` ;
- **Curseurs de souris** : `gsettings set org.gnome.desktop.interface cursor-theme …` ;
- **Fond d'écran** : cliquez sur une vignette puis **Appliquer le fond d'écran** (`picture-uri` et `picture-uri-dark`) ;
- **Extensions GNOME** : interrupteurs d'activation (`gnome-extensions enable/disable`).

Le réglage actuel de GNOME est affiché en haut de chaque section (« Actuel : … »). Le bouton **Actualiser**
relit les dossiers et les réglages.

### Paramètres de l'application

L'entrée **Paramètres** de la barre latérale (ou menu ☰ → Paramètres, raccourci `Ctrl+,`) propose :

- **Affichage des fiches** : « Dans la fenêtre » (pleine page avec bouton Retour) ou « Popup » ;
- **Barre de titre** : afficher/masquer les boutons Réduire et Maximiser, placer les boutons à gauche ou à droite ;
- **Polices d'écriture** : famille et taille pour la police de l'interface, des documents, à chasse fixe (terminal)
  et des barres de titre. « Appliquer les polices » enregistre les quatre polices avec `gsettings` ;
  « Polices par défaut » remet les polices GNOME d'origine.

La fiche détaillée d'un élément (page « Parcourir ») s'ouvre en pleine page dans la fenêtre avec un bouton **Retour**,
ou en popup si vous avez choisi ce mode. Sous l'aperçu, deux onglets regroupent la **Description** (dans un encadré) et le
**Téléchargement**. Si l'élément propose plusieurs fichiers (par exemple Tela-icon-theme), l'onglet Téléchargement affiche une liste
« Choisir un fichier » pour choisir la variante avant d'installer.

Un clic sur la photo principale ouvre la visionneuse : boutons + / − ou Ctrl + molette pour zoomer et réduire, bouton du
pourcentage (ou touche 0) pour ajuster à la fenêtre, glisser ou barres de défilement pour se déplacer, flèches ou boutons
précédent/suivant pour changer d'image, Échap pour fermer.

La catégorie **Extensions GNOME (extensions.gnome.org)** interroge le site officiel extensions.gnome.org et installe la version
compatible avec votre version de GNOME Shell.

## 6. Terminal intégré

L'onglet **Terminal** contient :

- le **journal des opérations** : téléchargements, installations, désinstallations, erreurs, mises à jour ;
- un **shell interactif** dans votre dossier personnel (VTE), ou un terminal de secours si VTE n'est pas installé.

Le bouton **Effacer le journal** vide uniquement le journal, pas le terminal.

## 7. Mises à jour automatiques

Par défaut, l'application :

1. vérifie au démarrage (et toutes les 6 heures) la dernière release GitHub ;
2. télécharge uniquement l'archive minimale `fedora-theme-studio-<version>.zip` (code de l'application + données, sans documentation ni dépôt complet) ;
3. remplace atomiquement son dossier installé ;
4. redémarre automatiquement sur la nouvelle version.

Le bandeau en haut de la fenêtre affiche la progression. En cas d'échec, il propose **Réessayer**.

Dans le menu **☰** :

- **Rechercher des mises à jour** : vérification manuelle (Ctrl+U).
- **Mises à jour automatiques** : case à cocher pour activer/désactiver le téléchargement automatique.
- **Redémarrer automatiquement** : case à cocher pour relancer l'application après une mise à jour.
- **Journal des modifications** : affiche `CHANGELOG.md` (F1).
- **À propos** : version, liens, licence.

## 8. Publier une nouvelle version (mainteneur)

1. Modifiez `src/fedora_theme_studio/__init__.py` (`__version__`) et complétez `CHANGELOG.md`.
2. Commit et push sur `main`.
3. Créez et poussez un tag :

   ```bash
   git tag v0.2.0
   git push origin v0.2.0
   ```

4. Le workflow GitHub Actions `.github/workflows/release.yml` construit l'archive minimale
   `dist/fedora-theme-studio-0.2.0.zip` et crée la release GitHub avec cette pièce jointe.
5. Les applications installées détectent la release et se mettent à jour seules.

## 9. Dépannage

- **« GTK 4 / Libadwaita manquant »** : l'application tente `dnf install -y` automatiquement. En cas d'échec, installez `python3-gobject gtk4 libadwaita` manuellement puis relancez.
- **Aucune mise à jour détectée** : vérifiez que la release GitHub contient bien
  `fedora-theme-studio-<version>.zip` (pas seulement « Source code »).
- **Limite de l'API gnome-look.org** : patientez quelques minutes (trop de requêtes depuis la même adresse).
- **Le thème GNOME Shell n'apparaît pas** : activez l'extension *User Themes* dans GNOME.
- **Extension non détectée** : déconnectez-vous puis reconnectez-vous.
- **Thème GTK 4 non appliqué aux applications Libadwaita** : GNOME 42+ gère le thème sombre/clair ;
  certains thèmes GTK 4 nécessitent `gsettings set org.gnome.desktop.interface gtk-theme '<nom>'`
  ou une copie dans `~/.config/gtk-4.0/`.
