#!/usr/bin/env bash
# Baut Papascape als AppImage und als .deb in den Ordner dist/.
# Braucht: uv, curl, binutils, squashfs-tools und dpkg-deb.
set -euo pipefail

cd "$(dirname "$0")/.."
VERSION=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' papascape/__init__.py)
BAU=$PWD/build
APP=$BAU/AppDir
PYTHON_VERSION=3.13
RUNTIME_URL=https://github.com/AppImage/type2-runtime/releases/download/${RUNTIME_TAG:-continuous}/runtime-x86_64

rm -rf "$BAU" dist
mkdir -p "$APP" dist

echo "== Eigenes Python, damit auf dem Zielrechner nichts installiert sein muss"
uv python install "$PYTHON_VERSION" --install-dir "$BAU/python" --no-bin
cp -a "$BAU"/python/cpython-"$PYTHON_VERSION".*/. "$APP/python"
PY=$APP/python/bin/python3
rm -f "$APP"/python/lib/python*/EXTERNALLY-MANAGED
"$PY" -m pip install --quiet --no-cache-dir --disable-pip-version-check -r requirements.txt
cp -r papascape "$APP/python/lib/python$PYTHON_VERSION/site-packages/"

echo "== Bibliotheken, die nicht jede Distribution mitbringt"
SEITEN=$APP/python/lib/python$PYTHON_VERSION/site-packages
# Bewusst aus Ubuntu 22.04: neuere Fassungen laufen nur auf neueren Systemen.
while read -r summe datei; do
    ziel=$BAU/debs/$(basename "$datei")
    curl -fsSL --retry 3 --create-dirs -o "$ziel" "https://archive.ubuntu.com/ubuntu/$datei"
    echo "$summe  $ziel" | sha256sum --check --quiet
    dpkg-deb -x "$ziel" "$BAU/debs/inhalt"
done <<'ENDE'
4dfe14a0ce681b823b740dabb3de84b3ce0958c9a404af61823b11f64047b0ef pool/main/x/xcb-util-wm/libxcb-icccm4_0.4.1-1.1build2_amd64.deb
b52babc3b4f2aa5241cac3a7888ce3b37d25a7f18867cae180e8cd11ec945cb9 pool/main/x/xcb-util-image/libxcb-image0_0.4.0-2_amd64.deb
1d62f96a793cc1aa0df860de3f7d83edea2fa461d97e2b3d4d7f7e7a10e55f42 pool/main/x/xcb-util-keysyms/libxcb-keysyms1_0.4.0-1build3_amd64.deb
f87659a2369430ed2acb1cdae54a06fa9d60727a6545594e213173ddb4377727 pool/main/x/xcb-util-renderutil/libxcb-render-util0_0.3.9-1build3_amd64.deb
237d51a378b93c1669ff193084ebeb6422fe1e2ea96c2e9a0099eac40992a345 pool/main/x/xcb-util/libxcb-util1_0.4.0-1build2_amd64.deb
4cf69af3ff6a60b63f9f6ea6e7d27471114c6bcbcf3f981f7b88f361029e5eb8 pool/main/libx/libxcb/libxcb-xkb1_1.14-3ubuntu3_amd64.deb
e29c40fab6e0f055218aee4c7e60cd61ea82283229d7ac7ac02e226e92a5b0d5 pool/main/libx/libxkbcommon/libxkbcommon-x11-0_1.4.0-1_amd64.deb
a0470edb237d52b71ad41f755c043164abed01423585ed5ea19525b3baaf84f7 pool/main/libx/libxkbcommon/libxkbcommon0_1.4.0-1_amd64.deb
c9b5d1ad4af57397b1bd77e0a92750e34419def134c0282a0836ae9efc07cf64 pool/universe/x/xcb-util-cursor/libxcb-cursor0_0.1.1-4ubuntu1_amd64.deb
ENDE
for bib in "$BAU"/debs/inhalt/usr/lib/x86_64-linux-gnu/*.so.*; do
    [ -L "$bib" ] && cp -L "$bib" "$SEITEN/PySide6/Qt/lib/"
done

echo "== Nicht benutzte Teile entfernen"
(
    cd "$SEITEN/PySide6"
    rm -rf Qt/qml Qt/libexec Qt/resources Qt/metatypes include typesystems glue doc examples scripts ./*.pyi \
        assistant designer linguist lupdate lrelease qmlformat qmllint qmlls balsam balsamui rcc uic svgtoqml qsb \
        Qt/plugins/{designer,qmltooling,sqldrivers,egldeviceintegrations,vectorimageformats}
    find Qt/translations -name '*.qm' ! -name 'qtbase_de.qm' ! -name 'qt_de.qm' -delete
    for m in Qml QmlCompiler QmlModels QmlMeta QmlWorkerScript QmlLocalStorage QmlNetwork QmlXmlListModel Quick \
             QuickControls2 QuickTest QuickWidgets QuickTemplates2 QuickLayouts QuickEffects QuickDialogs2 QuickShapes \
             Sql Test Designer DesignerComponents Help UiTools Concurrent OpenGLWidgets; do
        rm -f "Qt$m.abi3.so" Qt/lib/libQt6"$m"*.so.*
    done
    rm -f Qt/plugins/platforms/libq{eglfs,linuxfb,minimalegl,vkkhrdisplay,vnc,minimal}.so
)
"$PY" -m pip uninstall --quiet --yes pip
(cd "$APP/python" && rm -rf include share lib/python*/{test,idlelib,tkinter,turtledemo,ensurepip,lib2to3} \
    lib/libtcl* lib/libtk* lib/tcl* lib/tk* lib/itcl* lib/thread* lib/python*/lib-dynload/_tkinter* lib/pkgconfig)
find "$APP" -name __pycache__ -type d -prune -exec rm -rf {} +
"$PY" -m compileall -q "$APP/python/lib/python$PYTHON_VERSION" || true

cat > "$APP/AppRun" <<'ENDE'
#!/bin/sh
hier=$(dirname "$(readlink -f "$0")")
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
unset PYTHONHOME PYTHONPATH QT_PLUGIN_PATH
exec "$hier/python/bin/python3" -m papascape "$@"
ENDE
chmod +x "$APP/AppRun"
cp papascape/daten/papascape.desktop papascape/daten/papascape.svg "$APP/"
cp papascape/daten/papascape.svg "$APP/.DirIcon"
cp LICENSE "$APP/"

echo "== Probelauf des fertigen Pakets"
QT_QPA_PLATFORM=offscreen "$APP/AppRun" --selbsttest

echo "== Läuft es auch auf älteren Systemen?"
NEUSTE=$( (find "$APP" -type f \( -name '*.so*' -o -name 'python3*' \) -exec objdump -T {} + 2>/dev/null || true) |
    grep -o 'GLIBC_2\.[0-9]*' | sort -Vu | tail -1)
echo "Höchste benötigte Version: $NEUSTE"
[ "$(printf '%s\nGLIBC_2.34\n' "$NEUSTE" | sort -V | tail -1)" = GLIBC_2.34 ] || { echo "Zu neu" >&2; exit 1; }

echo "== AppImage"
curl -fsSL --retry 3 -o "$BAU/runtime" "$RUNTIME_URL"
mksquashfs "$APP" "$BAU/app.squashfs" -root-owned -noappend -comp zstd -Xcompression-level 19 -quiet -no-progress
AUSGABE=dist/Papascape-$VERSION-x86_64.AppImage
cat "$BAU/runtime" "$BAU/app.squashfs" > "$AUSGABE"
chmod +x "$AUSGABE"

echo "== Debian-Paket (Ubuntu, Mint, Debian)"
DEB=$BAU/deb
mkdir -p "$DEB/DEBIAN" "$DEB/opt" "$DEB/usr/bin" "$DEB/usr/share/applications" \
    "$DEB/usr/share/icons/hicolor/scalable/apps" "$DEB/usr/share/doc/papascape"
cp -a "$APP" "$DEB/opt/papascape"
ln -s /opt/papascape/AppRun "$DEB/usr/bin/papascape"
cp papascape/daten/papascape.desktop "$DEB/usr/share/applications/"
cp papascape/daten/papascape.svg "$DEB/usr/share/icons/hicolor/scalable/apps/"
cp LICENSE "$DEB/usr/share/doc/papascape/copyright"
cat > "$DEB/DEBIAN/control" <<ENDE
Package: papascape
Version: $VERSION
Architecture: amd64
Maintainer: cyberhirsch <50666797+cyberhirsch@users.noreply.github.com>
Section: graphics
Priority: optional
Installed-Size: $(du -sk "$DEB/opt" | cut -f1)
Depends: libc6 (>= 2.34), libegl1, libgl1, libfontconfig1, libdbus-1-3, libglib2.0-0 | libglib2.0-0t64, libxcb1, libx11-6, libx11-xcb1
Recommends: xdg-desktop-portal, cups-client
Homepage: https://github.com/cyberhirsch/papascape
Description: Einfaches Bildbearbeitungsprogramm auf Deutsch
 Fotos ansehen, bearbeiten, zu Collagen und GIFs machen, drucken und
 Bildschirmfotos aufnehmen. Gedacht für Einsteiger.
ENDE
chmod -R u+rwX,go+rX,go-w "$DEB"
dpkg-deb --root-owner-group -Zxz --build "$DEB" "dist/papascape_${VERSION}_amd64.deb" > /dev/null
(cd dist && sha256sum -- * > SHA256SUMS.txt)
ls -lh dist
