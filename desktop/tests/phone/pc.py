"""The PC's end of the pretend board: a pretend Marlin behind a TCP port. Prints each line it gets, with the time.

    python pc.py PORT [FAST]        FAST: how many times as fast as the real plotter it draws
"""
import os
import select
import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from fake_marlin import FakeMarlin

port, fast = int(sys.argv[1]), float(sys.argv[2]) if len(sys.argv) > 2 else 0
marlin = FakeMarlin(fast=fast, on_line=lambda _, line: print(f"{time.time():.2f} {line}", flush=True))
server = socket.create_server(("127.0.0.1", port))
while True:
    board, _ = server.accept()
    cable = os.open(marlin.name, os.O_RDWR | os.O_NOCTTY)
    print("# connected", flush=True)
    while True:
        ready, _, _ = select.select([board, cable], [], [])
        if board in ready:
            data = board.recv(4096)
            if not data:
                break
            os.write(cable, data)
        if cable in ready:
            board.sendall(os.read(cable, 4096))
    print("# gone", flush=True)
    os.close(cable)
