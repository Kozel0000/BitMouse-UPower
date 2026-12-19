"""Discover ATK HUB 3.2.37 BitMouse mice and query their battery over hidraw."""
from dataclasses import dataclass
import os
from pathlib import Path
import select
import time

from bitmouse_devices import DEVICES, MODELS

SYS_DEV_CHAR = Path('/sys/dev/char')


@dataclass(frozen=True)
class Device:
    path: Path
    sys_path: str
    product: int
    name: str
    receiver: bool


def has_control_collection(descriptor):
    """Match a top-level HID application collection, accounting for item encoding."""
    page = 0
    usages = []
    stack = []
    depth = 0
    pos = 0
    while pos < len(descriptor):
        prefix = descriptor[pos]
        pos += 1
        if prefix == 0xfe:
            if pos + 2 > len(descriptor):
                return False
            size = descriptor[pos]
            pos += 2 + size
            continue
        size = (0, 1, 2, 4)[prefix & 3]
        if pos + size > len(descriptor):
            return False
        value = int.from_bytes(descriptor[pos:pos + size], 'little')
        pos += size
        kind, tag = (prefix >> 2) & 3, prefix >> 4
        if kind == 1:
            if tag == 0:
                page = value
            elif tag == 10:
                stack.append(page)
            elif tag == 11 and stack:
                page = stack.pop()
        elif kind == 2 and tag == 0:
            usages.append((value >> 16, value & 0xffff) if size == 4 else (page, value))
        elif kind == 0:
            if tag == 10:
                if depth == 0 and value == 1 and (0xff05, 1) in usages:
                    return True
                depth += 1
            elif tag == 12:
                depth = max(0, depth - 1)
            usages.clear()
    return False


def discover(root=Path('/sys/class/hidraw'), dev_root=Path('/dev')):
    devices = []
    for entry in sorted(root.glob('hidraw*')):
        try:
            hid = (entry / 'device').resolve(strict=True)
            props = dict(line.split('=', 1) for line in (hid / 'uevent').read_text().splitlines() if '=' in line)
            bus, vendor, product = (int(n, 16) for n in props['HID_ID'].split(':'))
            if vendor != 0x373b or product not in DEVICES:
                continue
            if not has_control_collection((hid / 'report_descriptor').read_bytes()):
                continue
            name, receiver = DEVICES[product]
            devices.append(Device(dev_root / entry.name, str(hid), product, name, receiver))
        except (OSError, ValueError, KeyError):
            # Devices can disappear while sysfs is being scanned.
            continue
    return devices


def query(fd, command, receiver, timeout, *, model=False):
    payload = bytearray(63)
    payload[1:7] = bytes((0x72, 8 if model else 2, 0, int(receiver), command, 6 if model else 1))
    payload[0] = sum(payload[1:]) & 0xff
    report = bytes((8,)) + payload
    if os.write(fd, report) != len(report):
        raise OSError('incomplete HID report write')
    deadline = time.monotonic() + timeout
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not select.select([fd], [], [], remaining)[0]:
            raise TimeoutError(f'command 0x{command:02x} timed out')
        data = os.read(fd, 256)
        if len(data) >= (13 if model else 8) and data[5] == command:
            if model:
                if data[2] == 255:
                    raise OSError('model query rejected')
                return data[8], int.from_bytes(data[9:13], 'little')
            return data[7]


def read_battery(device, timeout=2.0, *, identify=False):
    fd = os.open(device.path, os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        number = os.fstat(fd).st_rdev
        sys_device = SYS_DEV_CHAR / f'{os.major(number)}:{os.minor(number)}' / 'device'
        if str(sys_device.resolve(strict=True)) != device.sys_path:
            raise OSError('hidraw device changed since discovery')
        level = query(fd, 0x07, device.receiver, timeout)
        charging = query(fd, 0x0f, device.receiver, timeout)
        name = None
        if identify:
            try:
                name = MODELS.get(query(fd, 0x4a, device.receiver, timeout, model=True))
            except (OSError, TimeoutError):
                pass
    finally:
        os.close(fd)
    if level > 100:
        raise ValueError(f'invalid battery percentage: {level}')
    if identify:
        return level, charging == 1, name
    return level, charging == 1
