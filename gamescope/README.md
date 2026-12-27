# gamescope in a window on a phone

gamescope runs a game on a screen of its own and enlarges the picture. Version 3.16.15 has three faults in its Wayland window, and
`wayland-touch-and-no-pointer.patch` fixes them:

- it crashed at the start when no mouse is connected (`CWaylandBackend::UpdateCursor` used a pointer that didn't exist)
- it ignored touch
- it crashed with games that open a window before the real one (`xdg_surface has never been configured`,
  [issue 1456](https://github.com/ValveSoftware/gamescope/issues/1456)). It now stays open and shows black in between, as proposed there

`keep-nested-size.patch` is for a gamescope with several X servers (`--xwayland-count 2`): with `GAMESCOPE_KEEP_NESTED_SIZE=1` no server gets
larger than the size given with `-w` and `-h`. Otherwise Steam raises them to the size of the output. The [Steam session](../steam-session)
uses it.

`menu-on-small-screens.patch`: gamescope recognizes Steam's menu by a width of more than 1200 pixels. With this patch, a window as wide as the
screen counts too. Otherwise the menu doesn't get the controller on screens of 1200 pixels or less. Apply the patches in this order.

`play` is a launch option for Steam: `/path/to/gamescope/play %command%`. Games then see 1200x540, enlarged to the whole screen.
In the [Steam session](../steam-session), where gamescope already runs, it just starts the game.
Both scripts expect the built programs in `bin/` and libluajit in `lib/`.

Measured on the Adreno 618 with a moving test picture on a hidden 60 Hz screen:

| | Frames per second |
|---|---|
| without gamescope | 57 |
| gamescope, normal enlarging | 55 to 57 |
| gamescope with FSR (`-F fsr`) | 22 |

Castle Crashers starts reliably with the fix and runs at about 60 pictures per second, but not evenly. On the 120 Hz screen, 29 to 63 % of
the pictures in play were up one refresh too long or too short, while a simple moving picture had 0.6 %. Many pictures come one refresh late, so
the likely cause is that the host compositor has only 8 ms per refresh while the graphics chip is busy with the game. This is not proven. A
frame limit of 60 didn't help. Running the chips at full speed helped a little. **Setting the screen to 60 Hz solved it**: 0 to 3 % uneven
pictures. `test/screen-test.sh` measures on the real screen how long each picture stays
up. It needs a second program, `bin/gamescope-log`, built with `frame-log.patch` on top. A hidden (headless) screen is no use for
this, because it has no fixed beat.

Sound: Castle Crashers asked for blocks of 240 samples (5 ms) and crackled. `play` therefore asks for 60 ms in total
(`PULSE_LATENCY_MSEC`), which gives blocks of 720 samples: 2 errors in 330 seconds instead of about 3 per second.
