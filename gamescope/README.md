# gamescope in a window on a phone

gamescope runs a game on a screen of its own and enlarges the picture. Version 3.16.15 has three faults in its Wayland window, and
`wayland-touch-and-no-pointer.patch` fixes them:

- it crashed at the start when no mouse is connected (`CWaylandBackend::UpdateCursor` used a pointer that didn't exist)
- it ignored touch
- it crashed with games that open a window before the real one (`xdg_surface has never been configured`,
  [issue 1456](https://github.com/ValveSoftware/gamescope/issues/1456)). It now stays open and shows black in between, as proposed there

`play` is a launch option for Steam: `/path/to/gamescope/play %command%`. Games then see 1200x540, enlarged to the whole screen, with pictures
handed out in an even beat of 60 per second.
Both scripts expect the built programs in `bin/` and libluajit in `lib/`.

Measured on the Adreno 618 with a moving test picture on a hidden 60 Hz screen:

| | Frames per second |
|---|---|
| without gamescope | 57 |
| gamescope, normal enlarging | 55 to 57 |
| gamescope with FSR (`-F fsr`) | 22 |

Castle Crashers runs in it, but less evenly than hoped. `test/screen-test.sh` measures on the real screen how long each picture stays
up. It needs a second program, `bin/gamescope-log`, built with `frame-log.patch` on top. A hidden (headless) screen is no use for
this, because it has no fixed beat.

Sound: Castle Crashers asked for blocks of 240 samples (5 ms) and crackled. `play` therefore asks for 60 ms in total
(`PULSE_LATENCY_MSEC`), which gives blocks of 720 samples.
