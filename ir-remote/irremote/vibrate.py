# SPDX-License-Identifier: GPL-3.0-or-later
"""A short buzz from the phone's vibration motor.

The motor is used directly, because the button effect of feedbackd can be too short to be felt. That needs access to the input device
(on Debian the group "input"). Without it the desktop's feedback service is asked instead."""
import fcntl
import glob
import os
import struct

UPLOAD, RUMBLE, EV_FF = 0x40304580, 0x50, 0x15
LENGTH = {'light': 25, 'medium': 45, 'strong': 80}      # milliseconds


def find():
    for path in glob.glob('/sys/class/input/event*/device/name'):
        try:
            with open(path) as f:
                name = f.read().lower()
            with open(os.path.join(os.path.dirname(path), 'capabilities', 'ff')) as f:
                can = f.read().strip() != '0'
        except OSError:
            continue
        if can and ('haptic' in name or 'vibra' in name):           # not the motors of a game controller
            return '/dev/input/' + path.split('/')[4]
    return None


class Motor:
    def __init__(self):
        self.fd, self.effects = None, {}

    def buzz(self, strength):
        """False if there is no motor that can be used"""
        try:
            if self.fd is None:
                self.fd = os.open(find() or '/dev/null/none', os.O_RDWR | os.O_CLOEXEC | os.O_NONBLOCK)
            if strength not in self.effects:
                e = bytearray(struct.pack('HhHHHHHxxHH28x', RUMBLE, -1, 0, 0, 0, LENGTH[strength], 0, 0xffff, 0xffff))
                fcntl.ioctl(self.fd, UPLOAD, e)
                self.effects[strength] = struct.unpack_from('h', e, 2)[0]
            os.write(self.fd, struct.pack('llHHi', 0, 0, EV_FF, self.effects[strength], 1))
            return True
        except OSError:
            if self.fd is not None:
                os.close(self.fd)
            self.fd, self.effects = None, {}
            return False
