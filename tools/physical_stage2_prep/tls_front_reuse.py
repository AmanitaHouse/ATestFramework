"""TlsFront and stage helpers reused from AmiGent tests/test_mcp_safety.py.

Source: AmanitaHouse/amigent @ f3990b6bcb1c08155da50701eea488d9ecf748ff
File: tests/test_mcp_safety.py (TlsFront, Tripwire, KeyedFake, _managed_stage, …)

This is not a new TLS simulator. Behaviour matches the pinned test facilities
so host-only assessment can run without importing the pytest test module.
"""

from __future__ import annotations

import contextlib
import os
import random
import socket
import ssl
import struct
import threading
import time
from pathlib import Path

from amigent import tls
from amigent.channel import CMD_CHANNEL, LOADED, TASKS, TEXT
from fakeamiga import FakeAmiga

DIR_OPCODE = 24

HOST = "127.0.0.1"
KEY = "atest-stage2-fictional-key"


def _close_socket(sock: socket.socket) -> None:
    with contextlib.suppress(OSError):
        sock.shutdown(socket.SHUT_RDWR)
    with contextlib.suppress(OSError):
        sock.close()


class _StoppableReader:
    def __init__(self, conn: socket.socket, stop: threading.Event | None):
        self.conn = conn
        self.stop = stop
        if stop is not None:
            conn.settimeout(0.1)

    def read(self, n: int) -> bytes:
        buf = bytearray()
        while len(buf) < n:
            if self.stop is not None and self.stop.is_set():
                return b""
            try:
                chunk = self.conn.recv(n - len(buf))
            except TimeoutError:
                continue
            if not chunk:
                return bytes(buf)
            buf += chunk
        return bytes(buf)


class Tripwire:
    def __init__(self, listener: socket.socket | None = None):
        if listener is None:
            listener, spare = _neighbours()
            spare.close()
        self.listener = listener
        self.listener.listen(8)
        self.listener.settimeout(0.1)
        self.port = self.listener.getsockname()[1]
        self.knocks = 0
        self.heard = b""
        self.log: list[tuple] = []
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._conns: set[socket.socket] = set()
        self._thread = threading.Thread(target=self._accept, daemon=True)
        self._thread.start()

    def close(self, timeout: float = 2.0) -> None:
        self._stop.set()
        _close_socket(self.listener)
        with self._lock:
            conns = list(self._conns)
        for conn in conns:
            _close_socket(conn)
        self._thread.join(timeout)

    def _accept(self):
        while not self._stop.is_set():
            try:
                conn, peer = self.listener.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            with self._lock:
                if self._stop.is_set():
                    with contextlib.suppress(OSError):
                        conn.close()
                    return
                self._conns.add(conn)
            conn.settimeout(None)
            self.knocks += 1
            said = b""
            try:
                conn.sendall(b"AMGT" + struct.pack(">HH", 6, 1))
                conn.settimeout(0.1)
                until = time.monotonic() + 1.0
                while not self._stop.is_set() and time.monotonic() < until:
                    try:
                        said = conn.recv(4096)
                        break
                    except TimeoutError:
                        continue
            except OSError:
                pass
            finally:
                with self._lock:
                    self._conns.discard(conn)
                with contextlib.suppress(OSError):
                    conn.close()
            self.heard += said
            self.log.append((peer, said[:40]))


class TlsFront:
    def __init__(self, listener: socket.socket, fake: FakeAmiga, certfile: Path, plain: bool = False):
        self.listener, self.fake, self.plain = listener, fake, plain
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.load_cert_chain(str(certfile))
        self.accepted = self.handshakes = 0
        self.refusing = False
        self.delay = 0.0
        self.port = listener.getsockname()[1]
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._raw_conns: set[socket.socket] = set()
        self._workers: list[threading.Thread] = []
        listener.listen(8)
        listener.settimeout(0.1)
        self._thread = threading.Thread(target=self._accept, daemon=True)
        self._thread.start()

    def close(self, timeout: float = 2.0) -> None:
        self.refusing = True
        self._stop.set()
        _close_socket(self.listener)
        deadline = time.monotonic() + timeout
        self._thread.join(max(0.0, deadline - time.monotonic()))
        with self._lock:
            raw_conns = list(self._raw_conns)
            workers = list(self._workers)
        for conn in raw_conns:
            _close_socket(conn)
        for worker in workers:
            worker.join(max(0.0, deadline - time.monotonic()))

    def refuse(self):
        self.refusing = True
        self._stop.set()
        port = self.port
        _close_socket(self.listener)
        self._thread.join(timeout=2.0)
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            try:
                socket.create_connection((HOST, port), 5).close()
            except ConnectionRefusedError:
                return
            except OSError:
                pass
            time.sleep(0.05)
        raise AssertionError(f"port {port} still takes connections")

    def _accept(self):
        while not self._stop.is_set():
            try:
                conn, _ = self.listener.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            if self.refusing or self._stop.is_set():
                with contextlib.suppress(OSError):
                    conn.close()
                return
            conn.settimeout(None)
            self.accepted += 1
            worker = threading.Thread(target=self._one, args=(conn,), daemon=True)
            with self._lock:
                if self._stop.is_set():
                    with contextlib.suppress(OSError):
                        conn.close()
                    return
                self._raw_conns.add(conn)
                self._workers.append(worker)
            worker.start()

    def _one(self, conn):
        raw = conn
        wrapped = None
        try:
            if self.delay and self._stop.wait(self.delay):
                return
            if not self.plain:
                wrapped = self.context.wrap_socket(conn, server_side=True)
                with self._lock:
                    self._raw_conns.discard(raw)
                self.handshakes += 1
                conn = wrapped
            if isinstance(self.fake, KeyedFake):
                self.fake._serve(conn, stop=self._stop)
            else:
                self.fake._serve(conn)
        except (OSError, ssl.SSLError):
            pass
        finally:
            with self._lock:
                self._raw_conns.discard(raw)
            with contextlib.suppress(OSError):
                conn.close()
            if wrapped is not None:
                with contextlib.suppress(OSError):
                    raw.close()


class KeyedFake(FakeAmiga):
    def __init__(self, key: str = KEY):
        super().__init__()
        self.protocol, self.key, self.keys_heard = 6, key, []
        # Seconds after a baseline-related opcode is counted before the reply
        # is written — used for in-flight interruption (existing FakeAmiga path).
        self.response_delay = 0.0
        self.add("SYS:C/Dir", b"dir")
        self.add("SYS:S/Startup-Sequence", b"; boot\n")

    def _serve(self, conn, stop: threading.Event | None = None):
        conn.sendall(b"AMGT" + struct.pack(">HH", self.protocol, 1))
        rd = _StoppableReader(conn, stop)
        try:
            head = rd.read(10)
            if len(head) != 10:
                return
            cmd, _, x, _, _, _ = struct.unpack(">BBHHHH", head)
            if cmd != 17:
                return
            heard = rd.read(x).decode("iso-8859-1")
            self.keys_heard.append(heard)
            if heard != self.key:
                conn.sendall(b"\1")
                return
            conn.sendall(b"\0")
            channel = False
            while len(head := rd.read(10)) == 10:
                cmd, arg, x, y, w, h = struct.unpack(">BBHHHH", head)
                self.counts[cmd] = self.counts.get(cmd, 0) + 1
                if self.response_delay:
                    if stop is not None:
                        if stop.wait(self.response_delay):
                            return
                    else:
                        time.sleep(self.response_delay)
                if cmd == CMD_CHANNEL:
                    channel = True
                    conn.sendall(b"\0")
                elif channel:
                    conn.sendall(self._channel(rd, cmd, arg, x, y, w, h))
        except (OSError, struct.error):
            pass
        finally:
            conn.close()

    def _channel(self, rd, cmd, arg, x, y, w, h):
        if cmd == TEXT:
            rd.read(x)
            # Communications loss after TEXT was accepted (post-transmission drop).
            if getattr(self, "drop_after_text", False):
                raise OSError("injected communications loss after TEXT")
            # Optional raw reply override for malformed-envelope rehearsals.
            malformed = getattr(self, "malformed_text_reply", None)
            if malformed is not None:
                if isinstance(malformed, bytes):
                    return malformed
                return bytes(malformed)
            # Optional TAB-separated I/W/L wire body for screen-text rehearsals.
            body = getattr(self, "screen_text_wire", "")
            if not isinstance(body, str):
                body = ""
            return self.text(body)
        if cmd in (LOADED, TASKS):
            rd.read(x)
            return self.text("")
        if cmd == DIR_OPCODE and getattr(self, "drop_after_dir", False):
            # Communications loss after the DIR request was accepted.
            rd.read(x)
            raise OSError("injected communications loss after DIR")
        return super()._channel(rd, cmd, arg, x, y, w, h)


def _bound(port: int) -> socket.socket:
    s = socket.socket()
    if os.name != "nt":
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind((HOST, port))
    except OSError:
        s.close()
        raise
    return s


def _neighbours() -> tuple[socket.socket, socket.socket]:
    for _ in range(200):
        port = random.randrange(20000, 31998)
        try:
            plain = _bound(port)
        except OSError:
            continue
        try:
            return plain, _bound(port + 1)
        except OSError:
            plain.close()
    raise RuntimeError("no two neighbouring free ports")


def _certificate(folder: Path, name: str) -> tuple[Path, bytes]:
    made = tls.make_certificate(HOST)
    if not made:
        raise RuntimeError("openssl unavailable; cannot mint temporary test certificates")
    folder.mkdir(parents=True, exist_ok=True)
    both = folder / f"{name}.pem"
    both.write_bytes(made[0])
    return both, made[1]


@contextlib.contextmanager
def managed_stage(tmp_path: Path):
    worlds: list[tuple[dict, TlsFront]] = []
    tmp_path = Path(tmp_path)
    tmp_path.mkdir(parents=True, exist_ok=True)

    def build(fake=None, pin="same", plain_tls=False):
        plain, tls_port = _neighbours()
        wire = ctl = front = made_fake = None
        try:
            served, certificate = _certificate(tmp_path, "served")
            if pin == "other":
                _, certificate = _certificate(tmp_path, "other")
            if pin:
                tls.remember(HOST, certificate)
            if fake is None:
                fake = made_fake = KeyedFake()
            wire = Tripwire(plain)
            front = TlsFront(tls_port, fake, served, plain=plain_tls)
            ctl = Tripwire()
        except BaseException:
            for obj in (ctl, front, wire, made_fake):
                if obj is not None:
                    with contextlib.suppress(OSError):
                        obj.close()
            if wire is None:
                with contextlib.suppress(OSError):
                    plain.close()
            if front is None:
                with contextlib.suppress(OSError):
                    tls_port.close()
            raise
        world = {
            "wire": wire,
            "ctl": ctl,
            "fake": fake,
            "front": front,
            "certificate": certificate,
            "served": served,
            "port": wire.port,
        }
        worlds.append((world, front))
        return world

    try:
        yield build
    finally:
        for world, original_front in reversed(worlds):
            for front in ({original_front, world.get("front")} - {None}):
                front.close()
            world["wire"].close()
            world["ctl"].close()
            with contextlib.suppress(OSError):
                world["fake"].close()
