# Findings

Things that cost time to find out, for others with this phone or this chip. All measured on one phone in December 2026.

## Sound
- **The audio processor (ADSP) is sometimes stuck after power-on.** Restarting it before the sound drivers load fixes that. Restarting it
  with a sound card loaded loses sound until a reboot.
- **The headphone chip (WCD9370) sometimes doesn't answer its first question** (`SDW_SCP_INTMASK1 write failed:-5`): 5 of 16 starts. On
  `62ed0000.soundwire` this turns off plug detection until the next restart (2 of 16), on `62ef0000` it did no harm. The read fails inside the
  interrupt handler that would also clear the blocked command queue, and nothing tries again. See kernel patch 07.
- **"Dummy Output" after login:** the sound server of the login screen and the user's one check the card at the same moment and both miss the
  speakers. Restarting WirePlumber helps.

- **Crackling, no real-time priority:** if an SSH login starts the user's session before the screen login, PipeWire starts without an active
  seat. polkit then refuses it real-time priority through rtkit (`allow_any` is `no`), and nothing asks again. Seen on 3 of 12 starts, each
  time with SSH more than a second earlier. Being in the group `pipewire`, for which Debian has limits in
  `/etc/security/limits.d/25-pw-rlimits.conf`, prevents it: after a restart with SSH first, the priority was there.

## Sleep
- Only light sleep (s2idle) with the lightest idle state (WFI) is allowed. Deeper idle states during sleep reset related phones.
- **`CLOCK_MONOTONIC` keeps running during this sleep**, so a program can't notice it by comparing with `CLOCK_BOOTTIME`. The counters in
  `/sys/power/suspend_stats` work.
- systemd's own watchdogs run on during light sleep and kill services at wake-up, so they are paused.
- The `hexagonrpcd` services have to stop before sleep, or the ADSP can crash on wake-up.
- 4 hours on battery: 57 % to 54 %. Awake with the screen off: 2.4 % per hour.
- Bluetooth died once after a sleep (`irq 153: nobody cared`). The serial driver ignored an interrupt that arrived while the port was
  shutting down. See kernel patch 05.

## Battery
- The driver counted from 4869 mAh, but this worn battery holds about 4035 mAh, measured over a charge from 7 % to full. The percentage
  therefore jumped after sleep. See kernel patch 03.

## Sensors
- The motion sensor sits behind the ADSP. It needs iio-sensor-proxy 3.9 with libssc, and two patches: programs that ask too early or that
  were running before the service never got an answer.
- GNOME turns automatic rotation off while a mouse is connected.
- Landscape: `left-up` belongs to `wl_output` transform 90 and `right-up` to 270. In phoc.ini, `rotate = 90` is right for the position
  that needs transform 270, and the other way round.

## Vibration
- The motor resonates at 205 Hz. The driver played 232 Hz, which was hardly noticeable. 115 steps in the wave instead of 102 give 206 Hz.

## Games
- Proton 11 for ARM64 with Valve's ARM client runs Sonic Mania, Castle Crashers and BioShock.
- Running all chips at full speed gave about 4 % in BioShock. A cooler mode cost 14 % and saved a quarter of the power.
- The display chip turns the picture only by 0 or 180 degrees, so gamescope can't use the screen directly in landscape. See
  [steam-session](../steam-session).
- A game that goes black when Steam's menu opens, with garbled pixels of 160x24 in the corner, has probably minimized itself after losing
  the focus. `--xwayland-count 2` for gamescope prevents it.
- When a session at 60 Hz ends, the display driver reports `vblank timeout` for 4 to 14 seconds. The change back to 120 Hz is suspected, not
  proven.
- Games were uneven at 120 Hz and even at 60 Hz: see [gamescope](../gamescope).
- Backbone One (USB-C, `358a:0202`): the orange button sends `BTN_MODE` only when it is held for about half a second. A quick click is not
  sent on the input devices, in the raw HID reports or on the iAP interface.
- Steam slow after a game: see [xwayland-fix](../xwayland-fix).
