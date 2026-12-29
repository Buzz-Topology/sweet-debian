# SPDX-License-Identifier: GPL-3.0-or-later
"""Sends signals through the kernel's infrared interface (/dev/lirc*)."""
import array
import errno
import fcntl
import glob
import os
import queue
import struct
import threading
import time

GET_FEATURES, SET_CARRIER, SET_DUTY = 0x80046900, 0x40046913, 0x40046915      # linux/lirc.h
CAN_SEND = 0x2
MOST_PULSES, MOST_US = 1023, 900_000        # the kernel takes at most 1024 values and 1 second at once


class NoTransmitter(OSError):
    pass


def find():
    """The first device that can send."""
    denied = False
    for path in sorted(glob.glob('/dev/lirc*')):
        try:
            fd = os.open(path, os.O_RDWR | os.O_CLOEXEC)
        except OSError as e:
            denied |= e.errno == errno.EACCES
            continue
        try:
            features = struct.unpack('I', fcntl.ioctl(fd, GET_FEATURES, bytes(4)))[0]
        except OSError:
            features = 0
        finally:
            os.close(fd)
        if features & CAN_SEND:
            return path
    if denied:
        raise NoTransmitter('You may not use the infrared transmitter. Add yourself to the group "video".')
    raise NoTransmitter('This device has no infrared transmitter.')


def split(pulses):
    """Cuts a long signal at its longest pauses: [(pulses, pause after them), ...]"""
    if len(pulses) <= MOST_PULSES and sum(pulses) <= MOST_US:
        return [(pulses, 0)]
    if len(pulses) < 3:
        raise ValueError('This signal has a pulse that is too long.')
    cut = max(range(1, len(pulses), 2), key=lambda i: (pulses[i], -abs(i - len(pulses) // 2)))
    if pulses[cut] < 5000:
        raise ValueError('This signal is too long to send.')        # a cut inside a code would garble it
    left, right = split(pulses[:cut]), split(pulses[cut + 1:])
    return left[:-1] + [(left[-1][0], pulses[cut])] + right


class Transmitter:
    """Sends in its own thread, so that the window never waits."""

    def __init__(self, on_error=print):
        self.on_error = on_error
        self.jobs = queue.Queue()
        self.toggle = False
        self.held = threading.Event()
        self.stopped = threading.Event()
        threading.Thread(target=self._work, daemon=True).start()

    def press(self, signal):
        """Sends once, and goes on until release() like a real remote."""
        self.held.set()
        self.jobs.put(('press', signal, None))

    def release(self, _signal=None):
        self.held.clear()

    def tap(self, signal):
        self.jobs.put(('tap', signal, None))

    def try_all(self, signals, pause, on_step, on_end):
        """Sends one after the other. on_step(i) is called before each, on_end(stopped) at the end."""
        self.stopped.clear()
        self.jobs.put(('all', signals, (pause, on_step, on_end)))

    def stop(self):
        self.stopped.set()
        self.held.clear()

    def _work(self):
        while True:
            kind, what, more = self.jobs.get()
            stopped = True
            try:
                if kind == 'all':
                    stopped = self._all(what, *more[:2])
                else:
                    self.toggle = not self.toggle       # tells the device that this is a new press
                    self._send(what, self.toggle, self.held if kind == 'press' else None)
            except (OSError, ValueError) as e:
                self.on_error(str(e) if isinstance(e, (ValueError, NoTransmitter)) else f'Sending failed: {e.strerror}')
            finally:
                if kind == 'all':
                    more[2](stopped)

    def _all(self, signals, pause, on_step):
        for i, s in enumerate(signals):
            if self.stopped.is_set():
                return True
            on_step(i)
            try:
                self._send(s, False)
            except ValueError:
                continue                                # one broken code must not end the search
            if self.stopped.wait(pause):
                return True
        return False

    def _send(self, signal, toggle, held=None):
        fd = os.open(find(), os.O_RDWR | os.O_CLOEXEC)
        try:
            fcntl.ioctl(fd, SET_CARRIER, struct.pack('I', signal.carrier()))
            duty = signal.duty_cycle if not signal.protocol else 0.33
            try:
                fcntl.ioctl(fd, SET_DUTY, struct.pack('I', max(1, min(99, round(duty * 100)))))
            except OSError:
                pass                                    # not every transmitter can do that
            sent = signal.pulses(0, toggle)
            self._write(fd, sent)
            n = max(1, signal_sends(signal))
            deadline = time.monotonic() + 15            # in case a release gets lost
            while held and held.is_set() and time.monotonic() < deadline:
                longer = signal.pulses(n + 1, toggle)   # what holding the button adds
                pause, burst = longer[len(sent)], longer[len(sent) + 1:]
                end = time.monotonic() + pause / 1e6
                while held.is_set() and (left := end - time.monotonic()) > 0:
                    time.sleep(min(left, 0.02))
                if not held.is_set():
                    break
                self._write(fd, burst)
                if n < 3:                               # from here on it repeats itself
                    n, sent = n + 1, longer
        finally:
            os.close(fd)

    @staticmethod
    def _write(fd, pulses):
        for part, pause in split(pulses):
            data = array.array('I', part)
            os.write(fd, data)                          # returns when it has been sent
            time.sleep(pause / 1e6)


def signal_sends(signal):
    from .protocols import least_sends
    return least_sends(signal.protocol) if signal.protocol else 1
