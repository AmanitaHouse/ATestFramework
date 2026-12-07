"""Stand-in emulator process for managed-session regressions.

Listens on 127.0.0.1:<port> like an emulator-owned endpoint.
"""

from __future__ import annotations

import argparse
import signal
import socket
import subprocess
import sys
import time


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--ignore-term", action="store_true")
    parser.add_argument("--no-listen", action="store_true")
    parser.add_argument("--exit-after", type=float, default=None)
    parser.add_argument("--spawn-child", action="store_true")
    parser.add_argument("--child-pid-file", default=None)
    args = parser.parse_args()

    if args.ignore_term:
        for name in ("SIGTERM", "SIGBREAK", "SIGINT"):
            signum = getattr(signal, name, None)
            if signum is not None:
                signal.signal(signum, signal.SIG_IGN)

    if args.spawn_child:
        child = subprocess.Popen([sys.executable, "-c", "import time\nwhile True: time.sleep(1)"])
        if args.child_pid_file:
            with open(args.child_pid_file, "w", encoding="ascii") as handle:
                handle.write(str(child.pid))

    server = None
    if not args.no_listen:
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        # Each accepted connection is closed here first, leaving the port in
        # TIME_WAIT; a later session on the same port must still bind on Linux.
        # Not on Windows, where SO_REUSEADDR would let it take a live listener's port.
        if sys.platform != "win32":
            server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(("127.0.0.1", args.port))
        server.listen(5)
        server.settimeout(0.2)

    started = time.monotonic()
    while True:
        if args.exit_after is not None and time.monotonic() - started > args.exit_after:
            return 3
        if server is None:
            time.sleep(0.2)
            continue
        try:
            conn, _ = server.accept()
            conn.close()
        except OSError:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
