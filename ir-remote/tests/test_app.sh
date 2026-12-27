#!/bin/bash
# test_app.sh FOLDER: runs test_app.py on a hidden screen of its own. The real screen and session are not touched.
out=$(readlink -f "$1"); here=$(dirname "$(readlink -f "$0")"); export XDG_RUNTIME_DIR=$(mktemp -d); chmod 700 "$XDG_RUNTIME_DIR"
printf '[output:HEADLESS-1]\nmode = 1080x2400\nscale = 2.5\n' > "$XDG_RUNTIME_DIR/phoc.ini"
unset WAYLAND_DISPLAY DISPLAY; export WLR_BACKENDS=headless WLR_LIBINPUT_NO_DEVICES=1 GSETTINGS_BACKEND=memory GTK_A11Y=none
timeout 80 dbus-run-session -- phoc -C "$XDG_RUNTIME_DIR/phoc.ini" -E "python3 '$here/test_app.py' '$out'" 2>&1 | grep -vE 'phoc-|wlr|libEGL|MESA|^$|\*\* \(process'; r=${PIPESTATUS[0]}
rm -rf "$XDG_RUNTIME_DIR"; exit $r
