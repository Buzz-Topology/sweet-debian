#!/bin/bash
# Builds infrared-remote-bluetooth_VERSION_all.deb, the service that the Bluetooth remotes need for Android and Google TV: build-package.sh [FOLDER]
set -e
version=1.0-6; out=$(readlink -f "${1:-.}"); cd "$(dirname "$(readlink -f "$0")")"; t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
l=$t/usr/lib/infrared-remote-keys; mkdir -p "$l" "$t/usr/lib/systemd/system" "$t/DEBIAN"
install -m755 infrared-remote-keys "$l/"; install -m644 ../irremote/hid.py ../irremote/gatt.py "$l/"; install -m644 infrared-remote-keys.service "$t/usr/lib/systemd/system/"
cat > "$t/DEBIAN/control" <<C
Package: infrared-remote-bluetooth
Version: $version
Architecture: all
Maintainer: sweet-debian <sweet-debian@users.noreply.github.com>
Depends: bluez (>= 5.66), python3 (>= 3.9), python3-gi, systemd
Section: utils
Priority: optional
Description: Bluetooth keyboard service of Infrared Remote
 Keeps the Bluetooth keyboard of the app Infrared Remote registered in BlueZ, so
 that paired Android and Google TV devices still take its keys after the app or
 the phone was restarted. Also keeps Bluetooth LE at 1 Mbit/s, without which
 some Intel chips and the chip of the phone lose their connection.
C
cat > "$t/DEBIAN/postinst" <<'C'
#!/bin/sh
set -e
if [ "$1" = configure ] && [ -d /run/systemd/system ]; then
    systemctl daemon-reload
    systemctl enable infrared-remote-keys.service
    systemctl restart infrared-remote-keys.service
fi
C
cat > "$t/DEBIAN/prerm" <<'C'
#!/bin/sh
set -e
if [ "$1" = remove ] && [ -d /run/systemd/system ]; then systemctl disable --now infrared-remote-keys.service; fi
C
cat > "$t/DEBIAN/postrm" <<'C'
#!/bin/sh
set -e
if [ "$1" = purge ]; then rm -rf /var/lib/infrared-remote-keys; fi
if [ -d /run/systemd/system ]; then systemctl daemon-reload; fi
C
chmod 755 "$t"/DEBIAN/p*; chmod -R go-w,a+rX "$t"
dpkg-deb --root-owner-group --build "$t" "$out/infrared-remote-bluetooth_${version}_all.deb"
