"""Joins a Wi-Fi network the frame knows or, when it can't, starts its own.

Networks are kept in /wifi.json, the last one that worked first. secrets.py only
seeds it, the first time.
"""

import asyncio
import json
import machine
import network
import os
import socket
import time
from asyncio import core
from inky_helper import network_connect, led_warn
from WIFI_CONFIG import COUNTRY

PATH = "/wifi.json"
SETUP_SSID = "PhotoFrame"
SETUP_IP = "192.168.4.1"
RETRY_MINUTES = 10  # between attempts to join the known networks again
MAX_NETWORKS = 5

_state = {
    "networks": [],  # [name, password]
    "setup_password": None,  # of the frame's own network
    "force_setup": False,  # at the next start, once
    "setup_on_screen": False,
}
setup_mode = False
setup_wanted = False  # someone is setting up, rather than just being out of range
failed = None  # name of the network that was just chosen but couldn't be joined
visible = []  # names of the networks around, strongest first

_sta = network.WLAN(network.STA_IF)
_ap = network.WLAN(network.AP_IF)


def _save():
    # written aside first, so that losing power can't lose the networks
    with open(PATH + ".tmp", "w") as f:
        json.dump(_state, f)
    os.rename(PATH + ".tmp", PATH)


def _load():
    try:
        with open(PATH) as f:
            _state.update(json.load(f))
    except (OSError, ValueError):
        try:
            import secrets

            _state["networks"] = [[secrets.WIFI_SSID, secrets.WIFI_PASSWORD]]
        except (ImportError, AttributeError):
            pass  # none to start with
    if not _state["setup_password"]:
        # kept, so that the one on screen stays right after a restart
        _state["setup_password"] = "".join(str(b % 10) for b in os.urandom(8))
        _save()


def scan():
    best = {}
    try:
        for ssid, _, _, rssi, _, _ in _sta.scan():
            name = ssid.decode()
            if name and rssi > best.get(name, -200):
                best[name] = rssi
    except (OSError, UnicodeError) as e:
        print("Wi-Fi scan:", e)
    visible[:] = sorted(best, key=lambda name: -best[name])[:20]


def _join(name, password, attempts):
    for attempt in range(1, attempts + 1):
        # gives up after 10 seconds, or as soon as the link fails
        network_connect(name, password or None)
        for _ in range(10):
            if _sta.isconnected() or _sta.status() < 0:
                break
            time.sleep(1)
        if _sta.isconnected():
            return True
        print("Wi-Fi attempt", attempt, "failed, status", _sta.status())
        _sta.disconnect()
        time.sleep(2)
    return False


def _join_known():
    """Try the networks in range first, then the others: they may be hidden."""
    global failed
    networks = _state["networks"]
    for in_range in (True, False):
        for entry in list(networks):
            name, password = entry
            if (name in visible) != in_range:
                continue
            if _join(name, password, 5 if in_range else 1):
                if networks[0] is not entry or "chosen" in _state:
                    if networks[0] is not entry:
                        failed = _state.get("chosen")
                    _state.pop("chosen", None)
                    # first, and without other passwords for the same network
                    networks[:] = [entry] + [e for e in networks if e[0] != name]
                    _save()
                return True
    failed = _state.pop("chosen", None)
    if failed:
        _save()
    return False


def start(hostname):
    """Get online. If that's not possible or not wanted, start the setup network."""
    global setup_mode, setup_wanted
    _load()
    network.country(COUNTRY)  # unlocks the right Wi-Fi channels, e.g. 12-13 in Europe
    network.hostname(hostname)  # many routers also resolve it, e.g. as photoframe.home
    _sta.active(True)
    scan()

    if _state["force_setup"]:
        _state["force_setup"] = False
        _save()
        setup_wanted = True
    elif _join_known():
        led_warn.off()  # a failed attempt switched it on
        return

    setup_mode = True
    setup_wanted = setup_wanted or failed is not None
    _ap.config(ssid=SETUP_SSID, key=_state["setup_password"], security=4)  # WPA2
    _ap.active(True)


def ip():
    return SETUP_IP if setup_mode else _sta.ifconfig()[0]


def online():
    return _sta.isconnected() and not setup_mode


def describe():
    """For the web page: never includes passwords."""
    return {
        "setup": setup_mode,
        "current": _sta.config("ssid") if online() else None,
        "known": list({name for name, _ in _state["networks"]}),
        "visible": visible,
        "failed": failed,
    }


def join_code():
    """What a QR code must say for a phone to join the setup network."""
    return "WIFI:T:WPA;S:{};P:{};;".format(SETUP_SSID, _state["setup_password"])


def setup_password():
    return _state["setup_password"]


def setup_on_screen():
    return _state["setup_on_screen"]


def note_setup_on_screen(shown):
    if shown != _state["setup_on_screen"]:
        _state["setup_on_screen"] = shown
        _save()


# Each of these takes effect at the next start


def choose(name, password):
    networks = _state["networks"]
    # ahead of any known password for it, which is dropped once this one works
    networks.insert(0, [name, password])
    del networks[MAX_NETWORKS:]
    _state["chosen"] = name
    _save()


def forget_all():
    _state["networks"] = []
    _state["setup_password"] = None
    _state.pop("chosen", None)
    _save()
    try:
        os.remove("/secrets.py")
    except OSError:
        pass


def force_setup():
    _state["force_setup"] = True
    _save()


async def restart():
    await asyncio.sleep(2)  # let the web response go out
    machine.reset()


async def leave_setup():
    """Restart once a known network can be joined, unless someone is setting up.

    Tries in the background, so the frame keeps working offline meanwhile.
    """
    while True:
        await asyncio.sleep(RETRY_MINUTES * 60)
        for name, password in list(_state["networks"]):
            if _ap.status("stations"):
                break
            try:
                _sta.connect(name, password or None)
            except OSError as e:
                print("Wi-Fi:", e)
            for _ in range(20):
                await asyncio.sleep(1)
                if _sta.isconnected():
                    machine.reset()
                if _sta.status() < 0:
                    break
            _sta.disconnect()


def _wait_readable(sock):
    yield core._io_queue.queue_read(sock)


async def answer_dns():
    """Send every name to the frame, so phones open the setup page on their own."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("0.0.0.0", 53))
    sock.setblocking(False)
    address = bytes(int(part) for part in SETUP_IP.split("."))
    while True:
        await _wait_readable(sock)
        try:
            query, sender = sock.recvfrom(512)
            end = query.find(b"\x00", 12) + 5  # of the question
            if len(query) < end or end < 17 or query[2] & 0x80:
                continue
            is_a = query[end - 4 : end - 2] == b"\x00\x01"
            sock.sendto(
                query[:2] + b"\x81\x80\x00\x01" + (b"\x00\x01" if is_a else b"\x00\x00")
                + b"\x00\x00\x00\x00" + query[12:end]
                + (b"\xc0\x0c\x00\x01\x00\x01\x00\x00\x00\x00\x00\x04" + address if is_a else b""),
                sender,
            )
        except OSError as e:
            print("DNS:", e)
