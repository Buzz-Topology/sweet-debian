#!/bin/sh
# Starts the self-built gamescope 3.16.15 (with touch, see the patch) and the one library that Debian doesn't have installed.
# GAMESCOPE_XWAYLAND picks another Xwayland. The one made for Phosh (WLR_XWAYLAND) must not be used in here, because
# gamescope handles explicit sync itself.
I=$(dirname "$(readlink -f "$0")")
export LD_LIBRARY_PATH="$I/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" PATH="$I/bin:$PATH" WLR_XWAYLAND="${GAMESCOPE_XWAYLAND:-/usr/bin/Xwayland}"
# FRAME_LOG=FILE writes down when each picture reached the screen (test/frames.py sums it up)
exec "$I/bin/gamescope${FRAME_LOG:+-log}" "$@"
