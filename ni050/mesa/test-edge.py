"""Exercise the client on a private Wayland socket, never the user's seat."""
import os
from pathlib import Path
import socket
import struct
import subprocess
import tempfile

here = Path(__file__).resolve().parent


def words(*args):
    return struct.pack(f"={len(args)}I", *args)


def string(text):
    value = text.encode() + b"\x00"
    return words(len(value)) + value.ljust((len(value)+3)//4*4, b"\x00")


def protocol(tmp):
    # The client is compiled unmodified apart from redirecting the helper
    # to /bin/echo. No interaction with actual session services.
    source = (here / "edge.c").read_text().replace(
        '"/usr/local/bin/nura-navigate","nura-navigate",(char *)NULL',
        '"/bin/echo","echo","BACK",(char *)NULL')
    assert "nura-navigate" not in source
    client = tmp / "client"
    subprocess.run(["cc", "-Wall", "-Werror", "-fsanitize=address,undefined",
                    "-I", here, "-x", "c", "-", "-lwayland-client", "-o", client],
                   input=source.encode(), check=True)
    server, fd = socket.socketpair()
    server.settimeout(4)
    env = {"WAYLAND_SOCKET": str(fd.fileno()), "ASAN_OPTIONS": "detect_leaks=0"}
    proc = subprocess.Popen([client], env=env, stdout=subprocess.PIPE, pass_fds=[fd.fileno()])
    fd.close()

    def emit(obj, op, body):
        server.sendall(words(obj, op | ((8+len(body)) << 16)) + body)

    def receive():
        obj, header = struct.unpack("=II", server.recv(8, socket.MSG_WAITALL))
        n = (header >> 16) - 8
        return obj, header & 65535, server.recv(n, socket.MSG_WAITALL) if n else b""

    def uint(data, pos=0):
        return struct.unpack_from("=I", data, pos)[0]

    obj, op, data = receive()
    assert (obj, op) == (1, 1)
    registry = uint(data)
    obj, op, data = receive()
    assert (obj, op) == (1, 0)
    sync = uint(data)
    for i, (iface, version) in enumerate([("wl_compositor", 1), ("wl_shm", 1),
                                         ("wl_seat", 3), ("zwlr_layer_shell_v1", 1)], 1):
        emit(registry, 0, words(i)+string(iface)+words(version))
    emit(sync, 0, words(1))
    emit(1, 1, words(sync))
    ids = {}
    for _ in range(4):
        obj, op, data = receive()
        assert (obj, op) == (registry, 0)
        ids[uint(data)] = uint(data, len(data)-4)
    emit(ids[3], 0, words(4))
    edges = []
    for i in range(2):
        obj, op, data = receive()
        assert (obj, op) == (ids[1], 0)
        surf = uint(data)
        obj, op, data = receive()
        assert (obj, op) == (ids[4], 0)
        layer = uint(data)
        assert data == words(layer, surf, 0, 3)+string("nura-edge")
        assert receive() == (layer, 0, words(44, 0))
        assert receive() == (layer, 1, words(11 if i else 7))
        assert receive() == (layer, 3, words(48, 0, 56, 0))
        assert receive() == (surf, 6, b"")
        edges.append(surf)
        emit(layer, 0, words(1+i, 44, 600))
    obj, op, data = receive()
    assert (obj, op) == (ids[3], 2)
    touch = uint(data)

    def commits(n):
        while n:
            obj, op, body = receive()
            if obj in edges and op == 6:
                n -= 1
    commits(2)

    def swipe(side, dx, dy=0, age=125, reverse=False):
        x = 41 if side else 2
        emit(touch, 0, words(1, 1000, edges[side], 2, x*256, 200*256))
        emit(touch, 2, words(1030, 2, ((x+dx)*256) & 0xffffffff, (200+dy)*256))
        if reverse:
            emit(touch, 2, words(1040, 2, x*256, 200*256))
        emit(touch, 1, words(2, 1000+age, 2))
        emit(touch, 3, b"")
    swipe(0, 5)
    swipe(0, 70, dy=70)
    swipe(1, -60, reverse=True)
    swipe(0, 78, age=900)
    swipe(0, 78)
    swipe(1, -78)
    commits(8)
    emit(layer, 1, b"")
    assert proc.communicate(timeout=3)[0].splitlines() == [b"BACK"] * 2
    assert proc.returncode == 0
    server.close()


def actions(tmp):
    for name, cmd in [("wtype", 'echo "$@"'), ("gdbus", """
case "$*" in
    *GetActive*) echo "$LOCK" ;;
    *SetVisible*) echo "hide" ;;
    *Visible*) echo "$OSK" ;;
esac""")]:
        path = tmp / name
        path.write_text("#!/bin/sh\n" + cmd)
        path.chmod(0o755)
    for lock, osk, expected in [
        ("(true,)", "(<false>,)", ""), ("", "(<false>,)", ""),
        ("(false,)", "unknown", ""), ("(false,)", "(<true>,)", "hide"),
        ("(false,)", "(<false>,)", "-k XF86Back")
    ]:
        answer = subprocess.check_output(["sh", here / "nura-navigate"],
            env={"PATH": f"{tmp}:/usr/bin", "LOCK": lock, "OSK": osk}, text=True)
        assert answer.strip() == expected


with tempfile.TemporaryDirectory() as d:
    protocol(Path(d))
    actions(Path(d))
print("PASS private Wayland socket, both edges, cancellation, timeout, lock and OSK policy")
