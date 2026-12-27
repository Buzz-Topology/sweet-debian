#!/bin/bash
# Measures on the real screen how evenly a 60 fps picture is shown, with and without gamescope, in standard and fast mode.
# Takes about 55 seconds. Don't touch the screen meanwhile. Results: test/result.txt
H=$(dirname "$(readlink -f "$0")"); L=$(mktemp -d); trap 'rm -rf "$L"' EXIT; B=$(sweet-speed 2>/dev/null); : > "$H/result.txt"
one() { # name, margin in ns (0 = normal), options...
    n=$1; z=$2; shift 2
    FRAME_LOG=$L/$n timeout -k 2 14 "$H/../gamescope.sh" --backend wayland -w 1200 -h 540 -W 2400 -H 1080 "$@" -f -- sh -c "
        [ $z = 0 ] || xprop -root -f GAMESCOPE_TUNEABLE_VBLANK_REDZONE 32c -set GAMESCOPE_TUNEABLE_VBLANK_REDZONE $z
        env -u FRAME_LOG GDK_BACKEND=x11 python3 '$H/moving-picture.py' 7" 2>&1 | grep -aE 'ANIM drew|SEGV|rror:' | sed "s/^/$n: /" >> "$H/result.txt"
    python3 -I "$H/frames.py" "$L/$n" >> "$H/result.txt" 2>&1; }
direct() { FRAME_LOG=$L/$1 GDK_BACKEND=wayland timeout -k 2 14 python3 "$H/moving-picture.py" 7 >/dev/null 2>&1; python3 -I "$H/frames.py" "$L/$1" >> "$H/result.txt" 2>&1; }
direct without-gamescope
one normal 0
one margin-4ms 4000000
one limit-60 0 --framerate-limit 60
if [ -z "$NO_SPEED" ]; then sweet-speed fast >/dev/null 2>&1; one fast-mode 0; one fast-margin-4ms 4000000; sweet-speed "${B:-standard}" >/dev/null 2>&1; fi
echo finished >> "$H/result.txt"
