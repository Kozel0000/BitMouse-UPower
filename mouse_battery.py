#!/usr/bin/env python3
"""Read an ATK NK mouse battery through its Linux hidraw receiver."""

import argparse
import os
from pathlib import Path
import select
import sys
import time

VID = "373b"
PID = "1216"


def find_receiver():
    for entry in sorted(Path('/sys/class/hidraw').glob('hidraw*')):
        device = (entry / 'device').resolve()
        if not any(
            (parent / 'idVendor').exists()
            and (parent / 'idProduct').exists()
            and (parent / 'idVendor').read_text().strip().lower() == VID
            and (parent / 'idProduct').read_text().strip().lower() == PID
            for parent in device.parents
        ):
            continue
        descriptor = (device / 'report_descriptor').read_bytes()
        if b'\x06\x05\xff\x09\x01\xa1\x01' in descriptor:
            return Path('/dev') / entry.name
    raise RuntimeError('未找到 ATK NK 接收器的 0xff05/0x01 HID 接口')


def query(fd, command, timeout):
    payload = bytearray(63)
    payload[1:7] = bytes((0x72, 2, 0, 1, command, 1))
    payload[0] = sum(payload[1:]) & 0xff
    report = bytes((8,)) + payload
    if os.write(fd, report) != len(report):
        raise RuntimeError('HID 请求写入不完整')
    deadline = time.monotonic() + timeout
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not select.select([fd], [], [], remaining)[0]:
            raise TimeoutError(f'命令 0x{command:02x} 查询超时，鼠标可能处于休眠或离线状态')
        data = os.read(fd, 256)
        if len(data) >= 8 and data[5] == command:
            return data[7]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--device', type=Path, help='手动指定 hidraw 路径')
    parser.add_argument('--timeout', type=float, default=5, help='每条命令的超时时间（秒）')
    args = parser.parse_args()
    path = args.device or find_receiver()
    fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
    try:
        level = query(fd, 0x07, args.timeout)
        charging = query(fd, 0x0f, args.timeout)
    finally:
        os.close(fd)
    print(f'设备: {path}\n电量: {level}%\n充电状态: {"充电中" if charging == 1 else "未充电"} (原始值 {charging})')


if __name__ == '__main__':
    try:
        main()
    except (OSError, RuntimeError, TimeoutError) as exc:
        print(f'读取失败: {exc}', file=sys.stderr)
        sys.exit(1)
