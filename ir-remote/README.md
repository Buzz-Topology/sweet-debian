# Infrared Remote

A remote control app for Linux phones with an infrared transmitter (`/dev/lirc*`). It uses the `.ir` files of the
[Flipper Zero](https://docs.flipper.net/zero/infrared), so the large collections made for it work here too.
Made for Debian on the Xiaomi Redmi Note 10 Pro, but nothing in it is specific to that phone.

- **Import** single `.ir` files or a whole folder, for example a copy of
  [Flipper-IRDB](https://github.com/Lucaslhm/Flipper-IRDB). Folders stay folders, and there is a search.
- **Find a device** without a file: the app sends the codes from Flipper's universal libraries (TV, audio, projector, air
  conditioner) one after the other until the device reacts, and saves the matching buttons as a remote.
- **Hold a button** and it repeats the way the original remote would.
- All 13 documented protocols and Pioneer (NEC, NECext, NEC42, NEC42ext, Samsung32, RC5, RC5X, RC6, SIRC, SIRC15, SIRC20,
  Kaseikyo, RCA), and raw signals.

It can't learn from another remote, because that needs a receiver.

## Install

    ./install.sh

Needs `python3-gi`, `gir1.2-gtk-4.0` and `gir1.2-adw-1`, and your user in the group `video`. Your remotes are plain `.ir` files in
`~/.local/share/infrared-remote`, and a Flipper Zero can read them.

## Tests

    tests/compare.sh FIRMWARE   # every protocol against the encoder of a flipperzero-firmware checkout
    tests/test_send.py          # sending, holding and long signals, without a transmitter
    tests/test_app.sh FOLDER    # the window on a hidden screen (needs phoc), pictures go to FOLDER

## Licence

GPL-3.0-or-later. The files in `library/` and the protocol layouts come from the
[Flipper Zero firmware](https://github.com/flipperdevices/flipperzero-firmware) (GPL-3.0).
