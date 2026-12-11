Name:           linxdock
Version:        0.1.0
Release:        1%{?dist}
Summary:        A macOS-style dock panel for Linux

License:        GPL-3.0-or-later
URL:            https://github.com/apapamarkou/linxdock
Source0:        %{name}-%{version}.tar.gz

BuildArch:      noarch
BuildRequires:  python3-pip
# openSUSE package names for Qt6 / Python bindings differ from Fedora
Requires:       python3 >= 3.11
Requires:       python3-qt6 >= 6.4
Requires:       python3-qt6-svg
Requires:       python3-pyxdg >= 0.28
Requires:       python3-xlib >= 0.33
Requires:       python3-tomli-w >= 1.0
Requires:       gtk3

%description
LinxDock is a macOS-style dock panel for Linux, supporting both X11 and
Wayland sessions. It provides a dock bar with application icons, drag-and-drop
reordering, zoom animations, folder icons, a trash icon, context menus, and a
settings panel for customisation.

%prep
%autosetup

%build
python3 -m pip install --no-build-isolation --prefix=%{buildroot}%{_prefix} .

%install
python3 -m pip install --no-build-isolation --root=%{buildroot} --prefix=%{_prefix} .
install -Dm644 src/linxdock/icons/linxdock.svg \
    %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/linxdock.svg
install -Dm644 src/linxdock/icons/linxdock-preferences.svg \
    %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/linxdock-preferences.svg
install -Dm644 packaging/specs/linxdock.desktop \
    %{buildroot}%{_datadir}/applications/linxdock.desktop
install -Dm644 packaging/specs/linxdock-preferences.desktop \
    %{buildroot}%{_datadir}/applications/linxdock-preferences.desktop
install -Dm644 LICENSE \
    %{buildroot}%{_datadir}/licenses/%{name}/LICENSE

%post
update-desktop-database %{_datadir}/applications &>/dev/null || :
gtk-update-icon-cache -f -t %{_datadir}/icons/hicolor &>/dev/null || :

%postun
update-desktop-database %{_datadir}/applications &>/dev/null || :
gtk-update-icon-cache -f -t %{_datadir}/icons/hicolor &>/dev/null || :

%files
%license LICENSE
%doc README.md
%{_datadir}/licenses/%{name}/
%{_bindir}/linxdock
%{_bindir}/linxdock-preferences
%{python3_sitelib}/linxdock/
%{python3_sitelib}/linxdock-*.dist-info/
%{_datadir}/icons/hicolor/scalable/apps/linxdock.svg
%{_datadir}/icons/hicolor/scalable/apps/linxdock-preferences.svg
%{_datadir}/applications/linxdock.desktop
%{_datadir}/applications/linxdock-preferences.desktop

%changelog
* Mon Jul 07 2025 Andrianos Papamarkou <papamarkoua@gmail.com> - 0.1.0
- Initial release
