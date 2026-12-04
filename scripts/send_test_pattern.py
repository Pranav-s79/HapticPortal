"""
Send test 5x5 matrices to the Pico W over UDP - no camera needed.

Use this to check Wi-Fi + motors before running the full hand-tracking app.
It sweeps a bright column left to right (motors 1-5 one at a time), then the
top rows (motor 6), the bottom rows (motor 7), then everything, then stops.

    python scripts/send_test_pattern.py              # uses PICO_IP from config
    python scripts/send_test_pattern.py --ip 10.0.0.42
"""

import argparse
import os
import socket
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    import config_hand_tracking as cfg
except Exception:
    cfg = None

FPS = 20


def packet(packet_id, cells):
    return b"DPTH" + struct.pack("<If", packet_id, time.time() % 1000.0) + bytes(cells)


def grid(fn):
    return [fn(r, c) for r in range(5) for c in range(5)]


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ip", default=getattr(cfg, "PICO_IP", None))
    parser.add_argument("--port", type=int, default=getattr(cfg, "PICO_PORT", 5000))
    parser.add_argument("--level", type=int, default=200, help="cell value 0-255")
    parser.add_argument("--hold", type=float, default=1.5, help="seconds per step")
    args = parser.parse_args()

    lv = max(0, min(255, args.level))
    steps = [(f"motor {c + 1} (column {c})", grid(lambda r, cc, c=c: lv if cc == c else 0))
             for c in range(5)]
    steps += [
        ("motor 6 (top rows)", grid(lambda r, c: lv if r <= 1 else 0)),
        ("motor 7 (bottom rows)", grid(lambda r, c: lv if r >= 3 else 0)),
        ("all motors", grid(lambda r, c: lv)),
        ("stop", grid(lambda r, c: 0)),
    ]

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    print(f"Sending to {args.ip}:{args.port}")
    pid = 0
    try:
        for name, cells in steps:
            print(" ->", name)
            end = time.time() + args.hold
            while time.time() < end:
                sock.sendto(packet(pid, cells), (args.ip, args.port))
                pid += 1
                time.sleep(1 / FPS)
    finally:
        sock.sendto(packet(pid, [0] * 25), (args.ip, args.port))
        print("Done (sent stop).")


if __name__ == "__main__":
    main()
