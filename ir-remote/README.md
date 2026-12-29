# Infrared Remote

A remote control app for Linux phones with an infrared transmitter (`/dev/lirc*`). It uses the `.ir` files of the
[Flipper Zero](https://docs.flipper.net/zero/infrared), so the large collections made for it work here too.
Made for Debian on the Xiaomi Redmi Note 10 Pro, but nothing in it is specific to that phone.

- **Import** single `.ir` files or a whole folder, for example a copy of
  [Flipper-IRDB](https://github.com/Lucaslhm/Flipper-IRDB). Folders stay folders, and there is a search.
- **Find a device** without a file: the app sends the codes from Flipper's universal libraries (TV, audio, projector, air
  conditioner) one after the other until the device reacts, and saves the matching buttons as a remote.
- **Favorites**: the star at the top of a remote puts it on the first page.
- **Settings**: size and shape of the buttons, how many extra buttons are in a row, names instead of icons, vibration and keeping the
  screen on. Vibration uses the motor directly if your user may (group `input`), and feedbackd otherwise.
- **Trash**: deleted remotes can be restored, or deleted for good.
- **Hold a button** and it repeats the way the original remote would.
- All 13 documented protocols and Pioneer (NEC, NECext, NEC42, NEC42ext, Samsung32, RC5, RC5X, RC6, SIRC, SIRC15, SIRC20,
  Kaseikyo, RCA), and raw signals.

It can't learn from another remote, because that needs a receiver.

## Bluetooth remotes

The phone can also be a Bluetooth keyboard, media remote and mouse for a TV box, computer or tablet. Nothing has to be installed there (BlueZ,
HID over GATT; the adapter has to support the peripheral role).

**For Android and Google TV, also install the service** (needs root, about 14 MB of memory):

    bluetooth-service/build-package.sh .
    sudo apt install ./infrared-remote-bluetooth_1.0-6_all.deb

Close the app before, and pair the device again afterwards. If it was paired before, forget the phone on the TV and restart the TV first, because
Android keeps the old layout of the keyboard until then. Android asks a keyboard for its keys only once, when it is paired. BlueZ forgets that
when the app is closed or the phone restarted, so without the service nothing arrives after that until the device is paired again. The service
keeps the keyboard registered and writes the keys into the connection that BlueZ already has (`pidfd_getfd`, so it has `CAP_SYS_PTRACE`). It only
sends the keyboard's own reports, only over encrypted connections, only to devices that read the keyboard after pairing, and only while the app
is open. Users in the group `bluetooth` can use it. It also keeps Bluetooth LE at 1 Mbit/s (`CAP_NET_ADMIN`): the WCN399x of this phone and Intel chips
both ask for 2 Mbit/s right after connecting, and then the phone's chip ends the connection (0x24). Keyboards and mice don't need more.

After the phone or the service was restarted, a device needs a few seconds more at its first connection ("The device is getting ready"). Devices keep a
copy of what the phone offers, and are told when it changes, but Android then ignores the keys until it connects once more, and Linux computers can
miss the message and go on without the keyboard. So the service waits until the device has nothing to ask any more. If it has not read the keyboard by
then, it is told again, and if that does not help it is disconnected once and comes back by itself. That also ends other Bluetooth connections
between the two, such as sound, for a moment.

- **Presets** for a TV box, media player, presentation, touchpad, computer, keyboard and number pad. Your own remotes can be saved as presets.
- **Editor**: rows of buttons, gaps, touchpads and typing fields. Every button has a name, icon, color and width, and sends a key, a media key, a
  combination such as Ctrl+Alt+Delete, a mouse button, a text, or several of these one after the other with pauses.
- The touchpad: one finger moves, a tap clicks, and a tap followed by a finger that stays down drags. Two fingers scroll (it runs on for a moment), a tap with two is a
  right click, and moving them apart or together zooms (Ctrl and the wheel). Three fingers: a tap is a middle click, swipes go back, forward, to the overview (Super) and
  to the desktop (Super+D). These, and four fingers, can be changed under ⋮ > Edit > ⋮ next to the touchpad > Gestures. Speed and direction are in the settings.
- The phone can only be paired while the page for it is open. Paired devices connect by themselves within seconds while a Bluetooth remote is open,
  and every connected device gets the keys. Characters are sent as on a US keyboard.
- With two or more paired devices, a switch at the top of each remote chooses which one gets its keys. Each remote remembers its choice. This needs the
  service (1.0-6 or later), because BlueZ alone can only send to all.
- If an Android TV box forgets the phone by itself after it was paired: BlueZ looks up its services over classic Bluetooth, which seems to spoil the pairing on Android 11
  (seen with an NVIDIA Shield TV). Set `ReverseServiceDiscovery = false` in `/etc/bluetooth/main.conf`, restart Bluetooth and pair it again. The phone then no longer looks up the
  services of devices that connect or pair by themselves.
- If a computer connects and leaves again and again, it may still have an old pairing. Remove the phone in its Bluetooth settings and pair it again.

They are small JSON files (`.btremote`), described in `irremote/btfile.py`.

## Install

    ./install.sh

Needs `python3-gi`, `gir1.2-gtk-4.0` and `gir1.2-adw-1` (libadwaita 1.7 or newer), and your user in the group `video`. Your remotes are plain `.ir` files in
`~/.local/share/infrared-remote`, and a Flipper Zero can read them.

## Tests

    tests/compare.sh FIRMWARE   # every protocol against the encoder of a flipperzero-firmware checkout
    tests/test_send.py          # sending, holding and long signals, without a transmitter
    tests/test_app.sh FOLDER    # the window on a hidden screen (needs phoc), pictures go to FOLDER
    tests/test_app.sh FOLDER test_bluetooth.py     # Bluetooth remotes with a pretend BlueZ and TV
    INFRARED_SERVICE=1 tests/test_app.sh FOLDER test_bluetooth.py     # the same with the service (add PART=1, 2, 3 or 4 for one part)
    tests/test_app.sh FOLDER test_touch.py         # the touchpad with real touches of several fingers, from a pretend touchscreen
    tests/test_start.py       # how the service gets a pretend TV and computer to take the keys, see fake_bluez.py for how difficult they are
    tests/test_service.py     # how the service borrows BlueZ's connection
    tests/test_app.sh FOLDER test_fit.py REMOTES   # looks for cut-off buttons in a folder of remotes, in several sizes

## Licence

GPL-3.0-or-later. The files in `library/` and the protocol layouts come from the
[Flipper Zero firmware](https://github.com/flipperdevices/flipperzero-firmware) (GPL-3.0).
