Single-board setup: camera -> Pico W -> motors

```
PC (hand_tracking_sprint2.py) --Wi-Fi/UDP--> Pico W (pico_w/main5x5.py) --I2C--> PCA9685 --> 7 motors
```

The PC sends the 5x5 depth matrix; the Pico W turns it into motor speeds itself.
No second Pico or UART link is needed.

## Wiring (all on the Pico W)
- PCA9685 SDA -> GP4, SCL -> GP5, GND -> GND
- Motor driver standby -> GP6, GP7, GP8
- Motors need their own power supply on the motor driver.

## Flash (Thonny)
1. Make sure the `micropython_pca9685` library is on the Pico W.
2. Check `WIFI_SSID` / `WIFI_PASSWORD` in `pico_w/main5x5.py`, save it to the
   Pico W as `/main.py`, run it, and note the IP it prints.
3. Put that IP in `config_hand_tracking.py` as `PICO_IP`. The PC must be on the same Wi-Fi.

## Test
- No camera: `.\.venv311\Scripts\python.exe scripts\send_test_pattern.py`
- With camera: `.\run_hand_tracking_sprint2.ps1` (press `s` to toggle sending)

## Tuning (top of `pico_w/main5x5.py`)
- `MOTOR_CELLS`: which 5x5 cells drive each motor; match it to the physical layout.
- `MAX_SPEED`, `DEADBAND`, `REVERSE`.
- Motors stop if no packet arrives for 300 ms (`FRAME_TIMEOUT_MS`).

Other files: `main.py` (receive and print only), `motor_test.py`, `udp_*_test.py` (link tests).
`pico/main.py` is from the old two-Pico setup and is no longer used.
