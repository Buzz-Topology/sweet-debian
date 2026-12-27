# Steam as a session of its own

Adds "Steam" to the login screen (GDM: the gear). It starts Steam's Big Picture on the whole screen, without Phosh or GNOME. Sleep, waking up,
rotation, sound, Castle Crashers and Batman: Arkham Asylum were tried on the phone.

```
phoc            draws on the screen in landscape, at 60 Hz
  rotate        turns the picture between the two landscape directions, like the phone is held
  gamescope     gives Steam and games 1200x540 and enlarges it to 2400x1080
    steam -gamepadui
buttons         volume, sleep, way out
```

phoc is Phosh's compositor, used here without Phosh. It is needed because this phone's display chip can't turn the picture by 90 degrees, so
gamescope can't use the screen directly.

gamescope runs two X servers, one for Steam and one for games, as on SteamOS. With a single one, opening Steam's menu took the focus from the
game. Batman (Direct3D 9, full screen) then seems to have minimized itself: a black screen with garbled pixels in the corner, while the game
ran on. `test/focus.c` shows the difference: it stands in for Steam and a game and reports who has the focus.

Known fault: when the session ends, the display can stall for 4 to 14 seconds before the login screen works. It recovers by itself.

| | |
|---|---|
| Volume keys | volume |
| Power, short | sleep. It wakes up **without a lock screen** |
| Way out | Steam's power menu, or hold both volume keys for 3 seconds. Unsaved progress in a game is lost |
| Settings | `~/.config/sweet-gaming.conf`, see [the package's README](package/usr/share/doc/sweet-gaming/README) |
| Log | `~/.local/state/sweet-gaming/log`. Steam writes into it too, so read it before you share it |

## Building

`build-package.sh FOLDER` makes the Debian package. FOLDER needs a built gamescope 3.16.15 with the patch from [gamescope](../gamescope), and
LuaJIT's library. The compiled files are not in here.

## On another phone

- `session` contains the name, size and refresh rate of the screen (`DSI-1`, 1080x2400).
- `buttons` contains the names of the button devices (`pm8941_pwrkey`, `pm8941_resin`, `gpio-keys`) and needs read access to them, here through
  the group `input`.
- Steam is expected in `~/.local/bin/steam` or in the search path.

`test/backbone-record.py` records everything a Backbone One controller sends. It showed that a quick click of its orange button never arrives.
Hold it for about half a second for Steam's menu, longer for the power menu.
