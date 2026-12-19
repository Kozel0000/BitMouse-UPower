"""Expose a mouse battery through Linux's userspace HID interface.

UHID structures follow the packed layouts in linux/uhid.h.  The HID report
uses the Generic Device Controls battery-strength and Battery System charging
usages, so the kernel can publish a power supply for the virtual mouse.
"""
import errno
import os
import struct
import time

# HID items: a mouse application, a minimal pointer report, and a separate
# input report containing battery percentage and charging state.
DESCRIPTOR = bytes((
    0x05, 0x01,        # Usage Page (Generic Desktop)
    0x09, 0x02,        # Usage (Mouse)
    0xa1, 0x01,        # Collection (Application)
    0x85, 0x01,        #   Report ID (1)
    0x09, 0x01,        #   Usage (Pointer)
    0xa1, 0x00,        #   Collection (Physical)
    0x05, 0x09,        #     Usage Page (Button)
    0x19, 0x01, 0x29, 0x03,
    0x15, 0x00, 0x25, 0x01,
    0x95, 0x03, 0x75, 0x01,
    0x81, 0x02,        #     Input (buttons)
    0x95, 0x01, 0x75, 0x05, 0x81, 0x03,
    0x05, 0x01, 0x09, 0x30, 0x09, 0x31,
    0x15, 0x81, 0x25, 0x7f,
    0x95, 0x02, 0x75, 0x08, 0x81, 0x06,
    0xc0,              #   End Collection
    0x85, 0x02,        #   Report ID (2)
    0x05, 0x06, 0x09, 0x20,  # Generic Device Controls: Battery Strength
    0x15, 0x01, 0x25, 0x65,  # 1..101 maps to 0..100%, including on Linux 6.12
    0x95, 0x01, 0x75, 0x08, 0x81, 0x02,
    0x05, 0x85, 0x09, 0x44,  # Battery System: Charging
    0x15, 0x00, 0x25, 0x01,
    0x95, 0x01, 0x75, 0x01, 0x81, 0x02,
    0x75, 0x07, 0x81, 0x03,
    0xc0,              # End Collection
))

# sizeof(struct uhid_event), including its largest union member.
EVENT_SIZE = 4376
DESTROY, START = 1, 2
GET_REPORT, GET_REPORT_REPLY = 9, 10
CREATE2, INPUT2, SET_REPORT, SET_REPORT_REPLY = 11, 12, 13, 14
INPUT_REPORT = 2
BATTERY_REPORT = 2
BUS_VIRTUAL = 6


def event(kind):
    return bytearray(struct.pack('=I', kind) + bytes(EVENT_SIZE - 4))


def _identity_field(value, size):
    encoded = value.encode('utf-8')
    if b'\0' in encoded or len(encoded) >= size:
        raise ValueError('UHID identity is too long')
    return encoded.ljust(size, b'\0')


class Battery:
    def __init__(self, name, identity, vendor, product, level, charging):
        fields = (
            _identity_field(name, 128),
            _identity_field('atk-battery/' + identity, 64),
            _identity_field(identity, 64),
        )
        self.level = level
        self.charging = charging
        self.repush_at = None
        self.fd = os.open('/dev/uhid', os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)
        try:
            create = event(CREATE2)
            header = struct.pack('=128s64s64sHHIIII', *fields, len(DESCRIPTOR),
                                 BUS_VIRTUAL, vendor, product, 0, 0)
            create[4:4 + len(header)] = header
            create[4 + len(header):4 + len(header) + len(DESCRIPTOR)] = DESCRIPTOR
            self._send(create)
            self.push()
        except BaseException:
            os.close(self.fd)
            raise

    def fileno(self):
        return self.fd

    def _send(self, message):
        if os.write(self.fd, message) != len(message):
            raise OSError('incomplete UHID event write')

    def report(self):
        return bytes((BATTERY_REPORT, self.level + 1, int(self.charging)))

    def push(self):
        message = event(INPUT2)
        report = self.report()
        struct.pack_into('=H', message, 4, len(report))
        message[6:6 + len(report)] = report
        self._send(message)

    def update(self, level, charging):
        if self.charging != charging:
            self.repush_at = time.monotonic() + 31
        self.level, self.charging = level, charging
        self.push()

    def service(self):
        while True:
            try:
                message = os.read(self.fd, EVENT_SIZE)
            except BlockingIOError:
                break
            if len(message) < 4:
                raise OSError('short UHID event')
            kind, = struct.unpack_from('=I', message)
            if kind == START:
                self.repush_at = time.monotonic() + 0.25
            elif kind == GET_REPORT and len(message) >= 10:
                request_id, report_id, report_type = struct.unpack_from('=IBB', message, 4)
                payload = self.report() if (report_id, report_type) == (BATTERY_REPORT, INPUT_REPORT) else b''
                reply = event(GET_REPORT_REPLY)
                struct.pack_into('=IHH', reply, 4, request_id, 0 if payload else errno.EIO, len(payload))
                reply[12:12 + len(payload)] = payload
                self._send(reply)
            elif kind == SET_REPORT and len(message) >= 8:
                request_id, = struct.unpack_from('=I', message, 4)
                reply = event(SET_REPORT_REPLY)
                struct.pack_into('=IH', reply, 4, request_id, errno.EIO)
                self._send(reply)
        if self.repush_at is not None and time.monotonic() >= self.repush_at:
            self.repush_at = None
            self.push()

    def close(self):
        try:
            self._send(event(DESTROY))
        finally:
            os.close(self.fd)
