# Spécification RPM de Fedora Theme Studio.
# Construite par .github/workflows/release.yml après substitution de @VERSION@ :
#   rpmbuild -bb --define "_topdir <topdir>" --define "app_dir <dossier_app>" \
#            --define "version <version>" <cette_spec>
# Le paquet est sans architecture (noarch) : code Python + données uniquement.

%global app_id io.github.nexgen999.FedoraThemeStudio
%global debug_package %{nil}

Name:           fedora-theme-studio
Version:        @VERSION@
Release:        1
Summary:        Installateur de thèmes GTK, GNOME Shell, icônes, curseurs, fonds d'écran et extensions
License:        MIT
URL:            https://github.com/nexgen999/PS5-Fedora_Desktop_Themer
BuildArch:      noarch

Requires:       python3
Requires:       python3-gobject
Requires:       gtk4
Requires:       libadwaita
Requires:       vte291-gtk4

%description
Fedora Theme Studio télécharge et installe des thèmes GTK (3 et 4), des thèmes
GNOME Shell, des icônes, des curseurs, des fonds d'écran et des extensions
depuis gnome-look.org et extensions.gnome.org. Il applique les réglages GNOME,
gère des presets et points de restauration, un gestionnaire de téléchargements
avec archives par catégorie, un terminal intégré, un journal des opérations,
un diagnostic de l'état du bureau et les mises à jour automatiques.

%prep
# Rien à préparer : les fichiers de l'application sont fournis par app_dir.

%build
# Application Python : rien à compiler.

%install
rm -rf %{buildroot}
install -d %{buildroot}%{_datadir}/%{name} \
           %{buildroot}%{_bindir} \
           %{buildroot}%{_datadir}/applications \
           %{buildroot}%{_datadir}/metainfo \
           %{buildroot}%{_datadir}/icons/hicolor/scalable/apps \
           %{buildroot}%{_datadir}/icons/hicolor/256x256/apps

cp -a %{app_dir}/src %{buildroot}%{_datadir}/%{name}/
cp -a %{app_dir}/data %{buildroot}%{_datadir}/%{name}/
cp -a %{app_dir}/bin %{buildroot}%{_datadir}/%{name}/
cp -a %{app_dir}/CHANGELOG.md %{buildroot}%{_datadir}/%{name}/
find %{buildroot}%{_datadir}/%{name} -type d -name __pycache__ -prune -exec rm -rf {} +
find %{buildroot}%{_datadir}/%{name} -type f -name '*.pyc' -delete
chmod 0755 %{buildroot}%{_datadir}/%{name}/bin/fedora-theme-studio
ln -s ../share/%{name}/bin/fedora-theme-studio %{buildroot}%{_bindir}/fedora-theme-studio

sed -e 's|@BIN@|%{_bindir}/fedora-theme-studio|g' \
    -e 's|@ICON@|%{app_id}|g' \
    %{app_dir}/data/%{app_id}.desktop \
    > %{buildroot}%{_datadir}/applications/%{app_id}.desktop
install -m 0644 %{app_dir}/data/%{app_id}.metainfo.xml %{buildroot}%{_datadir}/metainfo/
install -m 0644 %{app_dir}/data/%{app_id}.svg %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/
install -m 0644 %{app_dir}/data/%{app_id}.png %{buildroot}%{_datadir}/icons/hicolor/256x256/apps/

%files
%defattr(-,root,root,-)
%{_bindir}/fedora-theme-studio
%{_datadir}/%{name}
%{_datadir}/applications/%{app_id}.desktop
%{_datadir}/metainfo/%{app_id}.metainfo.xml
%{_datadir}/icons/hicolor/scalable/apps/%{app_id}.svg
%{_datadir}/icons/hicolor/256x256/apps/%{app_id}.png

%changelog
* Wed Dec 23 2026 Fedora Theme Studio <noreply@freebuff.com> - @VERSION@-1
- Version @VERSION@ : paquet RPM Fedora (GTK 4, Libadwaita, VTE).
