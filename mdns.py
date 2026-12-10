"""Answers mDNS (Bonjour/Avahi) lookups for <hostname>.local."""

import asyncio
import machine
import socket
import struct
from asyncio import core

GROUP = "224.0.0.251"
PORT = 5353
TYPE_A, TYPE_NSEC = 1, 47


def _ip_bytes(ip):
    return bytes(int(part) for part in ip.split("."))


def _free_port():
    """Take port 5353 back from the firmware's own mDNS responder.

    MicroPython for the Pico W starts lwIP's responder, which holds the port, but
    never attaches it to Wi-Fi, so it answers nothing and can't be stopped:
    https://github.com/micropython/micropython/pull/16641 (closed, not merged).
    Its control block (lwIP's struct udp_pcb) sits in static RAM: find it and change
    the port it's bound to. Write only if exactly one block looks right.
    """
    mem16, mem32 = machine.mem16, machine.mem32
    found = [
        port
        for port in range(0x20000002 + 12, 0x20010000, 4)
        if mem16[port] == PORT
        and mem16[port + 2] == 0  # no remote port
        and mem32[port - 10] & 0xFFFFFFFF == 0xFF000000  # TTL 255, no options
        and mem32[port + 14] >> 21 == 0x10000000 >> 21  # receive callback, in flash
        and mem32[port + 14] & 1  # ...which is Thumb code
    ]
    if len(found) == 1:
        mem16[found[0]] = 9  # the discard port


def _wait_readable(sock):
    yield core._io_queue.queue_read(sock)


class Responder:
    def __init__(self, hostname, ip):
        self.ip = _ip_bytes(ip)
        self.label = bytes([len(hostname)]) + hostname.lower().encode()
        self.name = self.label + b"\x05local\x00"

    def _asked_for(self, packet):
        """The record type asked of us, or None."""
        if len(packet) < 12 or packet[2] & 0x80:  # too short, or a response
            return None
        packet = packet.lower()
        at = packet.find(self.label, 12)
        while at != -1:
            end = at + len(self.label)
            if packet[end : end + 7] == b"\x05local\x00":
                end += 7
            elif end < len(packet) and packet[end] >= 0xC0:  # compressed ".local"
                end += 2
            else:
                end = len(packet)
            if end + 4 <= len(packet):
                # Answer whatever the type: the NSEC record says what doesn't exist.
                # Chrome asks for HTTPS too, and can't find the frame if ignored.
                return struct.unpack("!H", packet[end : end + 2])[0]
            at = packet.find(self.label, at + 1)
        return None

    def _response(self, legacy_id=None, kind=TYPE_A):
        legacy = legacy_id is not None
        ttl = 10 if legacy else 120
        cls = 1 if legacy else 0x8001  # with the "flush your cache" bit
        question = self.name + struct.pack("!HH", kind, 1) if legacy else b""
        return (
            struct.pack("!6H", legacy_id or 0, 0x8400, int(legacy), 1, 0, 1)
            + question
            + self.name + struct.pack("!HHIH", TYPE_A, cls, ttl, 4) + self.ip
            # NSEC: an A record is all there is, so don't wait for e.g. an IPv6 one
            + self.name + struct.pack("!HHIH", TYPE_NSEC, cls, ttl, len(self.name) + 3)
            + self.name + b"\x00\x01\x40"
        )

    async def run(self):
        _free_port()
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind(("0.0.0.0", PORT))
        sock.setsockopt(0, socket.IP_ADD_MEMBERSHIP, _ip_bytes(GROUP) + self.ip)
        sock.setblocking(False)

        for _ in range(2):
            sock.sendto(self._response(), (GROUP, PORT))
            await asyncio.sleep(1)

        while True:
            await _wait_readable(sock)
            try:
                packet, sender = sock.recvfrom(1024)
                kind = self._asked_for(packet)
                if kind is None:
                    continue
                if sender[1] == PORT:
                    sock.sendto(self._response(), (GROUP, PORT))
                else:  # a plain DNS client, which expects a direct reply
                    packet_id = struct.unpack("!H", packet[:2])[0]
                    sock.sendto(self._response(packet_id, kind), sender)
            except OSError as e:
                print("mDNS:", e)
