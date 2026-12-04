"""
Pico W: receive the 5x5 depth matrix from the camera PC over Wi-Fi and drive
the 7 motors on the PCA9685 directly (single board, no second Pico).

PC (hand_tracking_sprint2.py) --Wi-Fi/UDP--> Pico W --I2C--> PCA9685 --> motors

UDP packet from the PC (37 bytes):
    b"DPTH" + uint32 packet id + float32 timestamp + 25 matrix bytes
    (row-major 5x5, 0-255, higher = closer)

Wiring:
    PCA9685: SDA -> GP4, SCL -> GP5 (address 0x40), GND -> GND
    Motor driver standby pins: GP6, GP7, GP8

Needs the `micropython_pca9685` library on the Pico W (same as single_pca.py).
Upload with Thonny as /main.py on the Pico W. On boot it prints its IP:
put that in config_hand_tracking.py as PICO_IP.

Safety: all motors stop if no packet arrives for FRAME_TIMEOUT_MS.
"""

import machine
import network
import socket
import time
from machine import Pin
import micropython_pca9685 as pca9685


# ---------------------------------------------------------------- settings
WIFI_SSID = "TamuFabLab_STUDENT"
WIFI_PASSWORD = "TFL_Student609"

UDP_PORT = 5000
PACKET_HEADER = b"DPTH"
PACKET_SIZE = 37            # 4 header + 4 packet id + 4 timestamp + 25 matrix bytes

MAX_SPEED = 3000            # motor speed at matrix value 255 (PCA range 0-4095)
DEADBAND = 20               # average levels below this count as 0
REVERSE = False             # set True if the motors spin the wrong way
FRAME_TIMEOUT_MS = 300      # stop motors if the PC goes quiet this long
STATUS_EVERY = 30           # print every Nth packet

# PCA9685 channel pairs (forward, reverse) for each motor (from single_pca.py)
MOTOR_CHANNELS = {
    1: (0, 1),
    2: (2, 3),
    3: (4, 5),
    4: (8, 9),
    5: (10, 11),
    6: (12, 13),
    7: (14, 15),
}

# Which 5x5 cells (row, col) drive each motor. Row 0 is the top of the camera
# image. EDIT THIS to match where each motor physically sits.
# Default: motors 1-5 follow the five columns, motor 6 the top two rows,
# motor 7 the bottom two rows.
MOTOR_CELLS = {
    1: [(r, 0) for r in range(5)],
    2: [(r, 1) for r in range(5)],
    3: [(r, 2) for r in range(5)],
    4: [(r, 3) for r in range(5)],
    5: [(r, 4) for r in range(5)],
    6: [(r, c) for r in (0, 1) for c in range(5)],
    7: [(r, c) for r in (3, 4) for c in range(5)],
}


# ---------------------------------------------------------------- hardware
led = Pin("LED", Pin.OUT)
stby_pins = [Pin(6, Pin.OUT, value=1), Pin(7, Pin.OUT, value=1), Pin(8, Pin.OUT, value=1)]

i2c = machine.I2C(0, scl=Pin(5), sda=Pin(4))
pca = pca9685.PCA9685(i2c, address=0x40)
pca.frequency = 1000


def blink(count, on_ms=120, off_ms=120):
    for _ in range(count):
        led.on()
        time.sleep_ms(on_ms)
        led.off()
        time.sleep_ms(off_ms)


def set_motor(motor_id, speed):
    speed = max(-4095, min(4095, int(speed)))
    if REVERSE:
        speed = -speed
    ch_fwd, ch_rev = MOTOR_CHANNELS[motor_id]
    duty = min(65535, abs(speed) * 16)
    if speed > 0:
        pca.channels[ch_fwd].duty_cycle = duty
        pca.channels[ch_rev].duty_cycle = 0
    elif speed < 0:
        pca.channels[ch_fwd].duty_cycle = 0
        pca.channels[ch_rev].duty_cycle = duty
    else:
        pca.channels[ch_fwd].duty_cycle = 0
        pca.channels[ch_rev].duty_cycle = 0


def stop_all():
    for m_id in MOTOR_CHANNELS:
        set_motor(m_id, 0)


def matrix_to_speeds(matrix):
    """25 bytes (row-major 5x5) -> {motor_id: speed}."""
    speeds = {}
    for m_id, cells in MOTOR_CELLS.items():
        level = sum(matrix[r * 5 + c] for r, c in cells) / len(cells)
        if level < DEADBAND:
            level = 0
        speeds[m_id] = int(level * MAX_SPEED / 255)
    return speeds


# ---------------------------------------------------------------- network
def connect_wifi():
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if not wlan.isconnected():
        print("Connecting to Wi-Fi:", WIFI_SSID)
        wlan.connect(WIFI_SSID, WIFI_PASSWORD)
        start = time.ticks_ms()
        while not wlan.isconnected():
            if time.ticks_diff(time.ticks_ms(), start) > 20000:
                raise RuntimeError("Wi-Fi connection timed out after 20 s")
            led.toggle()
            time.sleep_ms(200)
    led.off()
    ip = wlan.ifconfig()[0]
    print("Wi-Fi connected. Pico W IP:", ip)
    return ip


def open_socket():
    addr = socket.getaddrinfo("0.0.0.0", UDP_PORT)[0][-1]
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(addr)
    sock.setblocking(False)
    return sock


def latest_matrix(sock):
    """Drain the socket and return the newest valid 25-byte matrix (or None)."""
    newest = None
    while True:
        try:
            packet, _ = sock.recvfrom(64)
        except OSError:
            return newest
        if len(packet) == PACKET_SIZE and packet[:4] == PACKET_HEADER:
            newest = packet[12:37]


# ---------------------------------------------------------------- main
def run():
    stop_all()  # make sure motors start stopped
    ip = connect_wifi()
    sock = open_socket()
    print("Listening on UDP port", UDP_PORT, "- driving motors directly")
    print('>>> Set PICO_IP = "{}" in config_hand_tracking.py'.format(ip))
    blink(3, on_ms=60, off_ms=60)

    last_rx_ms = time.ticks_ms()
    running = False
    count = 0

    while True:
        matrix = latest_matrix(sock)
        now = time.ticks_ms()

        if matrix is not None:
            last_rx_ms = now
            speeds = matrix_to_speeds(matrix)
            for m_id, spd in speeds.items():
                set_motor(m_id, spd)
            running = any(speeds.values())
            led.value(1 if running else 0)
            count += 1
            if count % STATUS_EVERY == 1:
                print("Packet #{} matrix: {}".format(count, list(matrix)))
                print("  speeds: {}".format([speeds[m] for m in sorted(speeds)]))
        elif running and time.ticks_diff(now, last_rx_ms) > FRAME_TIMEOUT_MS:
            stop_all()
            running = False
            led.off()
            print("No data from PC for {} ms - motors stopped".format(FRAME_TIMEOUT_MS))
        else:
            time.sleep_ms(5)


try:
    run()
except KeyboardInterrupt:
    print("Stopped by user")
except Exception as exc:
    print("Fatal error:", exc)
    blink(8, on_ms=80, off_ms=80)
finally:
    stop_all()
    led.off()
    print("All motors stopped.")
