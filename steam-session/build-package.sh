#!/bin/bash
# Builds the package: build-package.sh FOLDER, where FOLDER holds a built gamescope 3.16.15 with ../gamescope/wayland-touch-and-no-pointer.patch and
# keep-nested-size.patch and menu-on-small-screens.patch, prefix /usr/lib/sweet-gaming
# (bin/gamescope, bin/gamescopectl, bin/gamescopereaper, share/gamescope) and lib/libluajit-5.1.so.2 from Debian.
# Also needs gcc, wayland-scanner, libwayland-dev and libsystemd-dev.
set -e
g=$(readlink -f "${1:?folder with the built gamescope}"); cd "$(dirname "$(readlink -f "$0")")"
src=package; [ -d "$src" ] || src=root
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
cp -r "$src" "$t/p"; l=$t/p/usr/lib/sweet-gaming; mkdir -p "$l/bin" "$l/lib" "$l/share"
src/build.sh; install -m755 src/rotate "$g"/bin/{gamescope,gamescopectl,gamescopereaper} "$l/bin/"
install -m644 "$g/lib/libluajit-5.1.so.2" "$l/lib/"; rm -rf "$l/share/gamescope"; cp -r "$g/share/gamescope" "$l/share/"
[ -d ../gamescope ] && cat ../gamescope/{wayland-touch-and-no-pointer,keep-nested-size,menu-on-small-screens}.patch > "$t/p/usr/share/doc/sweet-gaming/gamescope.patch"
find "$t/p" -name __pycache__ -prune -exec rm -r {} +; chmod -R go-w,a+rX "$t/p"
dpkg-deb --root-owner-group --build "$t/p" "sweet-gaming_$(sed -n 's/^Version: //p' "$t/p/DEBIAN/control")_arm64.deb"
