# Debian on the Xiaomi Redmi Note 10 Pro (sweet)

Kernel patches, device support and small programs that make Debian 13 a usable system on this phone (Snapdragon 732G, SM7150),
with Phosh or GNOME. Everything here runs on one phone and was tested there. It is a record of a working setup, not an installer.

| Works | Details |
|---|---|
| Screen, touch, graphics, Wi-Fi, Bluetooth | |
| Speakers, built-in microphone, headphones | a headset's own microphone is untested |
| Sleep | light sleep, under 1 % of battery per hour |
| Rotation, automatic brightness | |
| Vibration, infrared | see [ir-remote](ir-remote) for a remote control app, also over Bluetooth |
| Charging, battery percentage | the capacity is learned from a full charge |
| Ultrawide camera | basic: 1080p with wrong colors |
| Steam (Valve's ARM client) | as a session of its own: [steam-session](steam-session), or in Phosh: [xwayland-fix](xwayland-fix) and [gamescope](gamescope) |

| Doesn't work | |
|---|---|
| Mobile data, calls, texts | not set up |
| 108 MP main camera, depth camera | no Linux driver |
| Front and macro cameras | drivers exist elsewhere, not in this kernel yet |

## What is in here

| Folder | What |
|---|---|
| [kernel](kernel) | Patches and settings for Linux 7.3.11, in the order in which they are applied |
| [sweet-support](sweet-support) | A Debian package with start-up order, sound profile, sleep preparation, sensors, speed modes and boot menu |
| [ir-remote](ir-remote) | A remote control app: infrared with Flipper Zero `.ir` files, and Bluetooth keyboard, media keys and touchpad for TV boxes and computers |
| [gamescope](gamescope) | Patches for gamescope in a window on phones: touch, no crash without a mouse, and a size limit |
| [steam-session](steam-session) | Steam Big Picture as a choice on the login screen, like on a Steam Deck |
| [xwayland-fix](xwayland-fix) | Stops Steam from getting slow after a game in Phosh |
| [gnome-extensions](gnome-extensions) | GNOME 48: bigger app grid, and a dock that opens from the lower corners |
| [phosh](phosh) | Screen scale 2 for Phosh, and a volume fix for the Backbone One controller |
| [tools](tools) | Vibration and infrared from the command line |
| [docs/findings.md](docs/findings.md) | What was found out on the way, with the evidence |

## Before you try any of this

- **Back up `modemst1`, `modemst2`, `fsg`, `fsc` and `persist` first and keep the copy.** They hold the IMEI and calibration of your phone
  and can't be downloaded again. Never write to them.
- This setup starts with U-Boot in the `boot` partition and systemd-boot after it. Debian's `qcom-phone-utils` has a kernel hook that
  rewrites `boot`, so the two don't go together.
- **The speakers run without Xiaomi's speaker protection.** Read [Speaker level](#speaker-level) before you touch the amplifier setting.
- The firmware files belong to Xiaomi and Qualcomm and are not in here. Take them from your own phone.
- No warranty. You can lose data or break the phone.

## Speaker level

> [!CAUTION]
> # ⚠️ RAISING THIS LEVEL CAN DESTROY YOUR SPEAKERS ⚠️
>
> **ABOVE THE DEFAULT OF 270 YOU CAN BURN OUT OR TEAR THE SPEAKERS, PERMANENTLY, WITHIN SECONDS AND WITHOUT ANY WARNING.**
>
> - **Nothing protects them here.** On Android, Xiaomi's software watches the heat and the movement of the speakers and turns the sound
>   down in time. That software doesn't exist on this system.
> - **Small steps are large.** 270 to 320 is 12.5 dB, about **18 times the power**. 270 to 360 is 22.5 dB, about **180 times the power**.
> - **The default isn't a tested safe limit either.** It is only the level that was in use here without visible trouble.
> - The amplifier's own safeguards protect the amplifier, **not the speaker**.
> - If it rattles, crackles or sounds strained, go back to 270 at once. The damage may already be done.
>
> **A blown speaker means opening the phone and replacing it. You do this entirely at your own risk.**

**How it is set by default.** Two AW88263S amplifiers drive the two speakers. Both have a level from 0 to 360 in steps of 0.25 dB, where
360 is the maximum:

| Level | Below the maximum | Where it comes from |
|---|---|---|
| 180 | 45 dB | the driver, before anything else sets it |
| **270** | **22.5 dB** | **the default here: ALSA sets new sound cards to 75 %, saves that and loads it at every start** |
| 349 | 2.75 dB | Xiaomi's own value in the amplifier's firmware file, **meant to be used only together with its protection software** |

The volume slider works in software on top of this and doesn't change it.

Show the level:

```bash
amixer -c Pro cget name='Speaker PCM Playback Volume'
```

Change it, here to the default. The second amplifier is called "Microphone" in the device tree, but it is a speaker. Set both to the same
number:

```bash
amixer -c Pro cset name='Speaker PCM Playback Volume' 270 && amixer -c Pro cset name='Microphone PCM Playback Volume' 270
```

A higher number is louder, **and everything in the red box applies from 271 on**. If the services that save sound settings at shutdown are
active, as they normally are on Debian, a changed level also comes back after a restart.

## Credits

- [sm7150-mainline/linux](https://github.com/sm7150-mainline/linux): the kernel support for this chip
- [parsaj-dev/sweet-mainline](https://github.com/parsaj-dev/sweet-mainline): many patches for this phone, including headphones, vibration
  and infrared
- [RedLicorice/linux-surya](https://github.com/RedLicorice/linux-surya) and
  [googlepixelA4/pixel4a-sunfish-pmos-touch](https://github.com/googlepixelA4/pixel4a-sunfish-pmos-touch): sleep on related phones
- [Flipper Zero firmware](https://github.com/flipperdevices/flipperzero-firmware): infrared protocols and code libraries
- [gamescope](https://github.com/ValveSoftware/gamescope), [iio-sensor-proxy](https://gitlab.freedesktop.org/hadess/iio-sensor-proxy),
  [libssc](https://codeberg.org/DylanVanAssche/libssc), HexagonRPC

Much of the work was done with Claude Code, running on the phone itself.

## Licence

GPL-3.0-or-later ([LICENSE](LICENSE)), except: `kernel/` and `sweet-support/patches/aw8624-driver.patch` are GPL-2.0 like Linux, and the
patches in `gamescope/` are under gamescope's BSD 2-clause licence, and `steam-session/src/wlr-output-management-unstable-v1.xml` is from
wlr-protocols and carries its own licence.
