import concurrent.futures
import os
from pathlib import Path
import socket
import struct
import tempfile
import threading
import unittest
from unittest.mock import patch

import atk_battery
import bitmouse
import uhid_battery


class BitMouseTests(unittest.TestCase):
    def test_collection_parser(self):
        self.assertTrue(bitmouse.has_control_collection(bytes.fromhex('06 05 ff 09 01 a1 01 c0')))
        self.assertTrue(bitmouse.has_control_collection(bytes.fromhex('0b 01 00 05 ff a1 01 c0')))
        self.assertFalse(bitmouse.has_control_collection(bytes.fromhex('06 05 ff 09 02 a1 01 c0')))
        self.assertFalse(bitmouse.has_control_collection(bytes.fromhex('06 05')))

    def test_discovery_filters_and_multiple_devices(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            root = base / 'hidraw'
            root.mkdir()
            for i, product in enumerate((0x1216, 0x1154, 0xffff)):
                hid = base / f'device{i}'
                hid.mkdir()
                (hid / 'uevent').write_text(f'HID_ID=0003:0000373B:{product:08X}\n')
                (hid / 'report_descriptor').write_bytes(bytes.fromhex('06 05 ff 09 01 a1 01 c0'))
                entry = root / f'hidraw{i}'
                entry.mkdir()
                (entry / 'device').symlink_to(hid)
            found = bitmouse.discover(root, base / 'dev')
            self.assertEqual({d.product for d in found}, {0x1216, 0x1154})
            self.assertTrue(next(d for d in found if d.product == 0x1216).receiver)
            self.assertFalse(next(d for d in found if d.product == 0x1154).receiver)

    def test_direct_and_receiver_requests_and_response_matching(self):
        for receiver in (False, True):
            with self.subTest(receiver=receiver):
                host, device = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
                try:
                    requests = []
                    def respond():
                        requests.append(device.recv(256))
                        device.send(bytes((9, 0, 0, 0, 0, 99, 0, 10)))
                        device.send(bytes((9, 0, 0, 0, 0, 7, 0, 73)))
                    worker = threading.Thread(target=respond)
                    worker.start()
                    self.assertEqual(bitmouse.query(host.fileno(), 7, receiver, 1), 73)
                    worker.join()
                    request = requests[0]
                    self.assertEqual(len(request), 64)
                    self.assertEqual(request[0], 8)
                    self.assertEqual(request[5], int(receiver))
                    self.assertEqual(request[1], sum(request[2:]) & 255)
                finally:
                    host.close()
                    device.close()

    def test_model_query(self):
        host, device = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
        requests = []
        def respond():
            requests.append(device.recv(256))
            device.send(bytes((8, 0x72, 8, 0, 1, 0x4a, 6, 0, 2, 4, 0, 0, 0)))
        worker = threading.Thread(target=respond)
        try:
            worker.start()
            self.assertEqual(bitmouse.query(host.fileno(), 0x4a, True, 1, model=True), (2, 4))
            worker.join()
            self.assertEqual(requests[0][1:8], bytes((sum(requests[0][2:]) & 255, 0x72, 8, 0, 1, 0x4a, 6)))
            self.assertEqual(bitmouse.MODELS[(2, 4)], 'ATK A9 Plus NK')
        finally:
            host.close()
            device.close()

    def test_reused_hidraw_is_not_queried(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            actual = root / 'actual'
            actual.mkdir()
            fd = os.open('/dev/null', os.O_RDWR)
            number = os.fstat(fd).st_rdev
            sys_entry = root / f'{os.major(number)}:{os.minor(number)}'
            sys_entry.mkdir()
            (sys_entry / 'device').symlink_to(actual)
            stale = bitmouse.Device(Path('/dev/hidraw3'), str(root / 'old'), 0x1216, 'Mouse', True)
            with patch('bitmouse.SYS_DEV_CHAR', root), patch('bitmouse.os.open', return_value=fd), patch('bitmouse.query') as query:
                with self.assertRaises(OSError):
                    bitmouse.read_battery(stale)
                query.assert_not_called()

    def test_timeout(self):
        host, device = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
        try:
            with self.assertRaises(TimeoutError):
                bitmouse.query(host.fileno(), 7, True, 0.01)
        finally:
            host.close()
            device.close()


class UhidTests(unittest.TestCase):
    def test_empty_full_and_charging_change(self):
        host, kernel = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
        host.setblocking(False)
        with patch('uhid_battery.os.open', return_value=host.detach()):
            battery = uhid_battery.Battery('Mouse', 'test', 0x373b, 0x1216, 0, False)
        try:
            create = kernel.recv(5000)
            self.assertIn(bytes((0x05, 0x06, 0x09, 0x20, 0x15, 0x01, 0x25, 0x65)), create[280:])
            self.assertEqual(kernel.recv(5000)[6:9], bytes((2, 1, 0)))
            with patch('uhid_battery.time.monotonic', return_value=10):
                battery.update(100, True)
            self.assertEqual(kernel.recv(5000)[6:9], bytes((2, 101, 1)))
            with patch('uhid_battery.time.monotonic', return_value=41):
                battery.service()
            self.assertEqual(kernel.recv(5000)[6:9], bytes((2, 101, 1)))
        finally:
            battery.close()
            kernel.close()

    def test_create_reports_and_kernel_requests(self):
        host, kernel = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
        host.setblocking(False)
        with patch('uhid_battery.os.open', return_value=host.detach()):
            battery = uhid_battery.Battery('Mouse', 'atk-test', 0x373b, 0x1216, 75, False)
        try:
            create = kernel.recv(5000)
            self.assertEqual(struct.unpack_from('=I', create)[0], 11)
            self.assertEqual(struct.unpack_from('=HHIIII', create, 260)[:4], (len(uhid_battery.DESCRIPTOR), 6, 0x373b, 0x1216))
            self.assertEqual(kernel.recv(5000)[6:9], bytes((2, 76, 0)))
            request = uhid_battery.event(9)
            struct.pack_into('=IBB', request, 4, 42, 2, 2)
            kernel.send(request)
            battery.service()
            reply = kernel.recv(5000)
            self.assertEqual(struct.unpack_from('=IHH', reply, 4), (42, 0, 3))
            self.assertEqual(reply[12:15], bytes((2, 76, 0)))
            battery.update(75, True)
            self.assertEqual(kernel.recv(5000)[6:9], bytes((2, 76, 1)))
            self.assertIsNotNone(battery.repush_at)
            with patch('uhid_battery.time.monotonic', return_value=battery.repush_at):
                battery.service()
            self.assertEqual(kernel.recv(5000)[6:9], bytes((2, 76, 1)))
            kernel.send(uhid_battery.event(2))
            with patch('uhid_battery.time.monotonic', return_value=100):
                battery.service()
            with patch('uhid_battery.time.monotonic', return_value=100.3):
                battery.service()
            self.assertEqual(kernel.recv(5000)[6:9], bytes((2, 76, 1)))
            request = uhid_battery.event(13)
            struct.pack_into('=I', request, 4, 43)
            kernel.send(request)
            battery.service()
            reply = kernel.recv(5000)
            self.assertEqual(struct.unpack_from('=IH', reply, 4), (43, 5))
        finally:
            battery.close()
            kernel.close()


class MonitorTests(unittest.TestCase):
    def test_removed_queued_poll_is_cancelled(self):
        device = bitmouse.Device(Path('/dev/hidraw3'), '/sys/device1', 0x1216, 'Mouse', True)
        monitor = atk_battery.Monitor()
        future = concurrent.futures.Future()
        monitor.devices[device.sys_path] = atk_battery.Tracked(device, future=future)
        try:
            with patch('atk_battery.bitmouse.discover', return_value=[]):
                monitor.scan(0)
            self.assertTrue(future.cancelled())
            self.assertEqual(monitor.devices, {})
        finally:
            monitor.selector.close()
            monitor.executor.shutdown()

    def test_replaced_device_waits_for_running_poll(self):
        device = bitmouse.Device(Path('/dev/hidraw3'), '/sys/device1', 0x1216, 'Mouse', True)
        replacement = bitmouse.Device(Path('/dev/hidraw4'), '/sys/device1', 0x1216, 'Mouse', True)
        monitor = atk_battery.Monitor()
        future = concurrent.futures.Future()
        future.set_running_or_notify_cancel()
        monitor.devices[device.sys_path] = atk_battery.Tracked(device, future=future)
        waiting = threading.Event()
        original_result = future.result
        def result(*args, **kwargs):
            waiting.set()
            return original_result(*args, **kwargs)
        try:
            with patch.object(future, 'result', side_effect=result), patch('atk_battery.bitmouse.discover', return_value=[replacement]):
                worker = threading.Thread(target=monitor.scan, args=(0,))
                worker.start()
                self.assertTrue(waiting.wait(1))
                self.assertIs(monitor.devices[device.sys_path].device, device)
                future.set_result((50, False))
                worker.join(1)
                self.assertFalse(worker.is_alive())
            self.assertIs(monitor.devices[device.sys_path].device, replacement)
        finally:
            if not future.done():
                future.set_result((50, False))
            if 'worker' in locals():
                worker.join(1)
            monitor.selector.close()
            monitor.executor.shutdown()

    def test_hotplug_failures_and_recovery(self):
        device = bitmouse.Device(Path('/dev/hidraw3'), '/sys/device1', 0x1216, 'Mouse', True)
        monitor = atk_battery.Monitor(interval=60)
        class Battery:
            def __init__(self, *args):
                self.closed = False
            def close(self):
                self.closed = True
            def update(self, *args):
                pass
        class Selector:
            def register(self, *args): pass
            def unregister(self, *args): pass
            def close(self): pass
        monitor.selector.close()
        monitor.selector = Selector()
        monitor.executor.shutdown()
        def completed(value=None, error=None):
            future = concurrent.futures.Future()
            if error is not None:
                future.set_exception(error)
            else:
                future.set_result(value)
            return future
        try:
            with patch('atk_battery.bitmouse.discover', return_value=[device]), patch('atk_battery.uhid_battery.Battery', Battery):
                monitor.scan(0)
                tracked = monitor.devices[device.sys_path]
                tracked.future = completed((40, False))
                monitor.update(1)
                first = tracked.battery
                self.assertIsNotNone(first)
                for now in (2, 3, 4):
                    tracked.future = completed(error=TimeoutError('offline'))
                    monitor.update(now)
                self.assertTrue(first.closed)
                self.assertIsNone(tracked.battery)
                tracked.future = completed((41, True))
                monitor.update(5)
                self.assertIsNotNone(tracked.battery)
            with patch('atk_battery.bitmouse.discover', return_value=[]):
                second = tracked.battery
                monitor.scan(6)
                self.assertTrue(second.closed)
                self.assertEqual(monitor.devices, {})
        finally:
            monitor.selector.close()


if __name__ == '__main__':
    unittest.main()
