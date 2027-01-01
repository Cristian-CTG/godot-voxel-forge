"""One question to a studio that listens (studio.py --listen SOCKET), for a program that cannot keep it open.

    python3 ask.py SOCKET REQUEST.json ANSWER.json [SECONDS]

Exit 3: nobody listens there. Stopped, or out of time: it tells the studio to close, and its Godot with it.
"""
import json, signal, socket, sys
from pathlib import Path


def stop(where):
    try:
        with socket.socket(socket.AF_UNIX) as c:
            c.settimeout(2)
            c.connect(where)
            c.sendall(b'{"method": "stop"}\n')
    except OSError:
        pass


def main():
    where, ask, out = sys.argv[1:4]
    seconds = float(sys.argv[4]) if len(sys.argv) > 4 else 120.0
    c = socket.socket(socket.AF_UNIX)
    try:
        c.connect(where)
    except OSError:
        sys.exit(3)

    def leave(*_):
        stop(where)
        sys.exit(4)

    signal.signal(signal.SIGTERM, leave)
    signal.signal(signal.SIGINT, leave)
    c.settimeout(seconds)
    try:
        with c, c.makefile("rw", encoding="utf-8") as f:
            f.write(Path(ask).read_text(encoding="utf-8").replace("\n", " ") + "\n")
            f.flush()
            got = f.readline()
    except (socket.timeout, TimeoutError):
        leave()
    if not got.strip():
        sys.exit("The studio closed before answering")
    json.loads(got)
    Path(out).write_text(got, encoding="utf-8")


if __name__ == "__main__":
    main()
