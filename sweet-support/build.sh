#!/bin/bash
# build.sh OLD.deb NEW.deb: builds the package from package/, with the compiled files from an existing package. Installs nothing.
set -e
[ $# = 2 ] || { echo "usage: build.sh OLD.deb NEW.deb" >&2; exit 1; }
here=$(dirname "$(readlink -f "$0")"); t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
dpkg-deb -R "$1" "$t/old"; cp -a "$here/package" "$t/new"
while read -r f; do install -D -m"$(stat -c %a "$t/old/$f")" "$t/old/$f" "$t/new/$f"; done < "$here/compiled-files.txt"
chmod -R go-w "$t/new"; dpkg-deb --root-owner-group --build "$t/new" "$2"
