# sweet-support

The Debian package that holds the setup together. `package/` is its content, readable, without compiled programs. Highlights:

| File | What for |
|---|---|
| `usr/lib/sweet/audio-start` | Restarts the audio processor (ADSP) once and loads the sound drivers when it is healthy |
| `usr/lib/sweet/sleep-prep` | Prepares light sleep. Without it, sleep can reset the phone |
| `usr/lib/sweet/boot-entry` | Boot menu entries. A new kernel starts as a test until `boot-entry good VERSION` |
| `usr/lib/sweet/usb-gadget` | Network and serial console over USB, phone at 172.16.42.1 |
| `usr/bin/sweet-speed` | Speed modes: fast, cool, standard |
| `usr/share/alsa/ucm2/Xiaomi/sweet/HiFi.conf` | Sound profile |

**It can't be built from this repository alone.** `compiled-files.txt` lists nine compiled files that are missing:

- the four kernel modules and the device tree are only for the older kernel `7.3.10-sm7150+`. The kernel in this repository has them built in.
- `iio-sensor-proxy` 3.9 (commit 0085ddf8, built with `-Dssc-support=enabled`) and `libssc` 0.4.4 can be rebuilt with the two patches in
  `patches/`: `early-claim` first, then `announce`.
- `hexagonrpcd` is a changed build of HexagonRPC 0.4 that writes a file when it is ready (`HEXAGONRPCD_READY_FILE`). Its source changes are
  not in here yet.

With an existing package, `./build.sh OLD.deb NEW.deb` takes the compiled files from it and the rest from `package/`.

SSH accepts passwords over the USB cable only (`etc/ssh/sshd_config.d/10-sweet.conf`). Everywhere else it needs a key.
