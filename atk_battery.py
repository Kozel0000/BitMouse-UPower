#!/usr/bin/env python3
"""Publish ATK BitMouse battery levels to UPower through UHID."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import hashlib
import logging
import selectors
import signal
import time

import bitmouse
import uhid_battery

LOG = logging.getLogger('atk-battery')


@dataclass
class Tracked:
    device: bitmouse.Device
    battery: object = None
    future: object = None
    next_poll: float = 0
    failures: int = 0
    identifying: bool = False


class Monitor:
    def __init__(self, interval=600, scan_interval=5, timeout=2):
        self.interval, self.scan_interval, self.timeout = interval, scan_interval, timeout
        self.devices = {}
        self.selector = selectors.DefaultSelector()
        self.executor = ThreadPoolExecutor(max_workers=8, thread_name_prefix='bitmouse')
        self.running = True

    def remove_battery(self, tracked):
        if tracked.battery is not None:
            battery, tracked.battery = tracked.battery, None
            self.selector.unregister(battery)
            try:
                battery.close()
            except OSError as exc:
                LOG.warning('UHID close: %s', exc)

    def retire(self, tracked):
        if tracked.future is not None and not tracked.future.cancel():
            try:
                tracked.future.result()
            except Exception:
                pass  # The device is gone; discard the old poll result.
        self.remove_battery(tracked)

    def scan(self, now):
        found = {d.sys_path: d for d in bitmouse.discover()}
        for key in self.devices.keys() - found.keys():
            tracked = self.devices.pop(key)
            self.retire(tracked)
            LOG.info('removed %s', tracked.device.path)
        for key, device in found.items():
            tracked = self.devices.get(key)
            if tracked is None:
                self.devices[key] = Tracked(device)
                LOG.info('found %s (%s)', device.name, device.path)
            elif tracked.device != device:
                self.retire(tracked)
                self.devices[key] = Tracked(device)

    def update(self, now):
        for tracked in self.devices.values():
            if tracked.future is not None and tracked.future.done():
                future, tracked.future = tracked.future, None
                try:
                    result = future.result()
                    if tracked.identifying:
                        level, charging, name = result
                    else:
                        level, charging = result
                        name = None
                    if tracked.battery is None:
                        identity = 'atk-' + hashlib.sha256(tracked.device.sys_path.encode()).hexdigest()[:20]
                        battery = uhid_battery.Battery(name or tracked.device.name, identity, 0x373b, tracked.device.product, level, charging)
                        try:
                            self.selector.register(battery, selectors.EVENT_READ, tracked)
                        except BaseException:
                            battery.close()
                            raise
                        tracked.battery = battery
                        LOG.info('%s online: %d%%, charging=%s', tracked.device.name, level, charging)
                    else:
                        tracked.battery.update(level, charging)
                    tracked.failures = 0
                    tracked.next_poll = now + self.interval
                except (OSError, TimeoutError, ValueError) as exc:
                    tracked.failures += 1
                    tracked.next_poll = now + min(self.interval, 10)
                    LOG.warning('%s: %s', tracked.device.path, exc)
                    if tracked.failures >= 3:
                        self.remove_battery(tracked)
            if tracked.future is None and now >= tracked.next_poll:
                tracked.identifying = tracked.battery is None
                tracked.future = self.executor.submit(bitmouse.read_battery, tracked.device, self.timeout, identify=tracked.identifying)

    def run(self):
        next_scan = 0
        try:
            while self.running:
                now = time.monotonic()
                if now >= next_scan:
                    self.scan(now)
                    next_scan = now + self.scan_interval
                self.update(now)
                for key, _ in self.selector.select(0.2):
                    tracked = key.data
                    try:
                        tracked.battery.service()
                    except OSError as exc:
                        LOG.warning('%s: UHID: %s', tracked.device.path, exc)
                        self.remove_battery(tracked)
                        tracked.next_poll = time.monotonic() + 10
                for tracked in self.devices.values():
                    if tracked.battery is not None:
                        try:
                            tracked.battery.service()
                        except OSError as exc:
                            LOG.warning('%s: UHID: %s', tracked.device.path, exc)
                            self.remove_battery(tracked)
                            tracked.next_poll = time.monotonic() + 10
        finally:
            for tracked in self.devices.values():
                self.remove_battery(tracked)
            self.selector.close()
            self.executor.shutdown(wait=True, cancel_futures=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--interval', type=float, default=600, help='battery polling interval in seconds (default: 600)')
    parser.add_argument('--scan-interval', type=float, default=5, help='device scan interval in seconds (default: 5)')
    parser.add_argument('--timeout', type=float, default=2, help='timeout per HID query in seconds (default: 2)')
    args = parser.parse_args()
    if min(args.interval, args.scan_interval, args.timeout) <= 0:
        parser.error('intervals and timeout must be positive')
    logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
    monitor = Monitor(args.interval, args.scan_interval, args.timeout)
    def stop(_signum, _frame):
        monitor.running = False
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    monitor.run()


if __name__ == '__main__':
    main()
