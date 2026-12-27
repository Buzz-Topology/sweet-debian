# Kernel 7.3.11 for sweet

`config` holds the settings, `patches/` the changes on top of Linux 7.3.10. Apply them in order:

    tar xf linux-7.3.10.tar.xz && cd linux-7.3.10
    for p in ../patches/*; do
        case $p in
            *.url) curl -L "$(cat "$p")" | xz -d | patch -p1 ;;
            *.xz)  xz -dc "$p" | patch -p1 ;;
            *)     patch -p1 < "$p" ;;
        esac
    done
    cp ../config .config
    make ARCH=arm64 olddefconfig && make ARCH=arm64 -j8 Image.gz modules dtbs vmlinuz.efi

systemd-boot needs `arch/arm64/boot/vmlinuz.efi`. The device tree is `qcom/sm7150-xiaomi-sweet.dtb`. A full build took 31 minutes on the phone
and heated it to 94 °C.

| Patch | What it does | State |
|---|---|---|
| 01 | Support for SM7150 and this phone, from sm7150-mainline | in use |
| 02 | Battery count, vibration, headphones, microphone, infrared, small fixes, mostly from sweet-mainline | in use |
| 03 | Learns the battery's real capacity, and the percentage no longer jumps | in use, full discharge untested |
| 04 | Headphones are noticed at once instead of after 4 seconds | in use |
| 05 | Bluetooth no longer dies when data arrives while going to sleep | in use, the fault is too rare to prove it |
| 06 | Official update to 7.3.11 | in use |
| 07 | Tries again when the headphone chip doesn't answer at start-up | **only simulated, not run on a phone yet** |

Patch 03 starts from the design capacity. A known value can be set, in µAh:
`echo 4035000 | sudo tee /sys/class/power_supply/qcom_qg/charge_full`
