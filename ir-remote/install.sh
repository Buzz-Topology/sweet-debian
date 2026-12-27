#!/bin/bash
# Adds Infrared Remote to your own app list. No sudo needed. The app stays in this folder, so don't move it afterwards.
# To remove it again: ./install.sh remove (your remotes in ~/.local/share/infrared-remote are kept)
set -e
here=$(dirname "$(readlink -f "$0")"); id=io.github.sweetdebian.InfraredRemote; d=${XDG_DATA_HOME:-$HOME/.local/share}
files=("$d/applications/$id.desktop" "$d/icons/hicolor/scalable/apps/$id.svg" "$d/mime/packages/$id.xml")
if [ "$1" = remove ]; then
    rm -f "${files[@]}"
else
    python3 -c 'import gi; gi.require_version("Gtk", "4.0"); gi.require_version("Adw", "1")' 2>/dev/null || { echo "Missing: sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1" >&2; exit 1; }
    mkdir -p "${files[@]%/*}"
    sed "s|@DIR@|$here|" "$here/data/$id.desktop" > "${files[0]}"
    install -m644 "$here/data/$id.svg" "${files[1]}"
    install -m644 "$here/data/$id.xml" "${files[2]}"
fi
update-mime-database "$d/mime" 2>/dev/null || true
update-desktop-database "$d/applications" 2>/dev/null || true
if [ "$1" = remove ]; then echo "Infrared Remote is removed from the app list."; else echo "Infrared Remote is in your app list."; fi
