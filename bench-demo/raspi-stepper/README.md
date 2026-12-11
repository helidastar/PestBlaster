# Turntable stepper test from the Raspberry Pi 5 (first demo guide, Pi version)

Written 11 Dec 2026. Same test as the ESP32 version (bench-demo/stepper-test/stepper_test.ino and movement-test-guide.md Part 4), but the **Raspberry Pi 5 drives the A4988**. The A4988, the motor, the capacitor, the 12 V battery side and the breadboard layout stay exactly as they are. Only the 4 signal wires and the 3.3 V / GND links move from the ESP32 to the Pi.

Code: `pi_stepper_test.py` (this folder). It has been checked on a laptop with gpiozero's fake (mock) pins only. **It has not run on the real Pi yet.**

---

## 1. How it works (plain words)

The Pi only sends tiny 3.3 V signals: "take one step" (STEP), "which way" (DIR) and "driver on/off" (EN). The A4988 takes 12 V from the battery and pushes the current through the motor coils. The Pi never touches 12 V.

- 1/16 microstep (MS1, MS2, MS3 on 3.3 V): 200 × 16 = **3200 microsteps = 1 motor turn**.
- Belt 80 teeth / 16 teeth = 5, so **16 000 microsteps = 1 disc turn**, and 1 disc degree = 16 000 / 360 = **44.4 microsteps**.
- Speed: 1 ms between steps (same as the sketch). One motor turn takes about 3.2 s plus Python overhead; `t 30` (1333 steps) about 1.5 s; `t 360` (16 000 steps) about 17 to 20 s. Slow on purpose for a first test.

## 2. Parts

| Code | Part | Status |
|---|---|---|
| – | Raspberry Pi 5 with its microSD card (Raspberry Pi OS) | Have (the same Pi used as detect server) |
| – | Pi 5 power: USB-C 5 V 5 A (27 W) adapter | Use the Pi's own adapter. Do not power the Pi from the bench rails |
| R1 | NEMA 17 17HS4401 | Have |
| E2 | A4988 driver (only 1, no spare) | Have, already on the breadboard |
| E3 | 100 µF 25 V capacitor | Have, already on VMOT/GND |
| R7 | KW12 home switch (optional for this test) | Have |
| – | 12 V 7 Ah battery, 5 A fuse + holder, switch | Have |
| – | Female-to-male jumpers: **6** (Pi header → breadboard) | From the bench pack |
| – | Laptop on the same Wi-Fi as the Pi (to log in with SSH) | Have |
| – | Multimeter (Vref, coil check) | Have |

Female-to-male jumper count: STEP, DIR, EN, home switch, 3.3 V, GND = 6.

## 3. Wiring

### 3a. Pi header pins used

Pi pin numbers below are the **physical header pin numbers** (1 to 40). Pin 1 is the corner pin at the end of the header **farthest from the USB and Ethernet ports**, in the row **toward the middle of the board** (odd pins 1, 3, 5... are the inner row; even pins 2, 4, 6... are the row at the board edge). The code uses the GPIO numbers.

| Signal | Pi GPIO | Pi header pin | Goes to on the breadboard |
|---|---|---|---|
| 3.3 V | 3V3 | **pin 1** | bottom + rail (the 3.3 V rail) |
| GND | GND | **pin 9** (or 6, 14, 20, 25) | bottom − rail |
| STEP | **GPIO17** | **pin 11** | A4988 STEP (e12) |
| DIR | **GPIO27** | **pin 13** | A4988 DIR (e13) |
| EN | **GPIO22** | **pin 15** | A4988 EN (e6). LOW = driver on |
| Home switch | **GPIO23** | **pin 16** | one switch leg; other leg to the − rail. Pressed = LOW (code turns the internal pull-up on) |

Why these pins: none of them is used by I²C (GPIO2/3), SPI (GPIO7 to 11), UART (GPIO14/15) or the ID EEPROM (GPIO0/1), and the blueprint uses no Pi header pins (the Pi only talks to the ESP32 over Wi-Fi, and its shutdown button goes to the J2 pads, not the header). Nothing else in the project is on them.

**Never put 5 V (pins 2 and 4) on the breadboard.** Pins 2 and 4 are next to pin 1. A 5 V wire on the 3.3 V rail would put 5 V into the Pi's GPIO through the A4988 and can kill the Pi.

### 3b. Breadboard (unchanged from movement-test-guide.md Part 4)

A4988 in rows e and f, columns 6 to 13:
- Row e: EN (6), MS1 (7), MS2 (8), MS3 (9), RST (10), SLP (11), STEP (12), DIR (13).
- Row f: VMOT (6), GND (7), 2B (8), 2A (9), 1A (10), 1B (11), VDD (12), GND (13).
- Rails: top + = 12 V, top − = GND. Bottom + = **3.3 V (now from the Pi)**, bottom − = GND.

### 3c. Full wire list (fuse OUT while you wire, Pi OFF)

| # | From | To | Wire |
|---|---|---|---|
| 1 | Pi pin 1 (3V3) | bottom + rail | F-M jumper |
| 2 | Pi pin 9 (GND) | bottom − rail | F-M jumper |
| 3 | bottom − rail | top − rail (one link) | M-M |
| 4 | A4988 VDD (f12) | bottom + rail (3.3 V, never 5 V) | M-M |
| 5 | A4988 GND (f7) | bottom − rail | M-M |
| 6 | A4988 GND (f13) | bottom − rail | M-M |
| 7 | MS1 (e7), MS2 (e8), MS3 (e9) | bottom + rail (gives 1/16 step) | M-M ×3 |
| 8 | RST (e10) | SLP (e11), one short jumper | M-M |
| 9 | Pi pin 15 (GPIO22) | EN (e6) | F-M jumper |
| 10 | Pi pin 11 (GPIO17) | STEP (e12) | F-M jumper |
| 11 | Pi pin 13 (GPIO27) | DIR (e13) | F-M jumper |
| 12 | top + rail (12 V) | VMOT (f6). The only wire on that strip | soldered pigtail |
| 13 | 100 µF 25 V capacitor | + leg in f6, − (striped) leg in f7 | – |
| 14 | Motor coil A: red / blue (measured 9 Dec) | hole below 1A / hole below 1B | F-M on the motor wire |
| 15 | Motor coil B: green / black | hole below 2A / hole below 2B | F-M on the motor wire |
| 16 | Home switch (optional): one leg | Pi pin 16 (GPIO23) | 2-core lead |
| 17 | Home switch: other leg | bottom − rail | 2-core lead |
| 18 | Battery + → 5 A fuse → switch | top + rail (12 V) | pigtail |
| 19 | Battery − | top − rail | pigtail |

If wires 1 to 11 were going to the ESP32 before: unplug the ESP32 ends (3V3, GND, GPIO41, 42, 47, 1) and the ESP32 itself from the breadboard rails. Do not leave the ESP32 3V3 and the Pi 3V3 both on the bottom + rail.

### 3d. Rules

1. **VDD on 3.3 V, not 5 V.** The A4988 reads "high" above 0.7 × VDD. With VDD = 3.3 V that is 0.7 × 3.3 = 2.31 V, and the Pi gives 3.3 V. (With VDD = 5 V it would need 3.5 V, more than the Pi gives.)
2. **12 V never goes on the bottom rails or near the Pi.** 12 V only goes into the VMOT column.
3. **All grounds join:** battery −, both A4988 GND pins, both − rails, Pi GND (pin 9). Without the Pi GND link the STEP signal has no reference and the motor will skip or buzz.
4. **Never plug or unplug the motor while VMOT has power.** It burns the A4988, and there is no spare.
5. **Pi powered from its own USB-C adapter only.**

## 4. Prepare the Pi (once)

### 4a. Wi-Fi (open item: new network)

The stepper code does **not** use Wi-Fi. Wi-Fi is only needed so the laptop can log in to the Pi (SSH) and copy or `git pull` the code. The Pi is getting a new Wi-Fi connection, and its name and password are not known yet, so they are **not** in this guide.

Where the Wi-Fi setting goes: on the Pi itself, in NetworkManager. With a monitor + keyboard on the Pi (or while it is still on a network it already knows), run:

```
sudo nmcli dev wifi connect "<WIFI NAME>" password "<WIFI PASSWORD>"
```

Notes:
- If the network is a phone hotspot, set it to 2.4 GHz or "Maximise compatibility" (iPhone), as for the ESP32.
- Then find the Pi's address: `hostname -I` on the Pi (first number), or look at the hotspot's connected-devices list.
- No Wi-Fi at all on the day? Plug a monitor + keyboard into the Pi and run everything below on the Pi directly. The test still works.

### 4b. Log in from the laptop

On the laptop (same Wi-Fi), in PowerShell:

```
ssh <pi user>@<Pi IP>
```

(`<pi user>` is the username set when the SD card was made. Not recorded in our files; open item.)

### 4c. Check the GPIO library is there

```
python3 -c "import gpiozero, lgpio; print('ok')"
```

Run it with the Pi's own `python3`, **not inside the training venv** (if the prompt starts with `(venv)` or similar, type `deactivate` first; the venv does not see the system gpiozero). Raspberry Pi OS (Bookworm) desktop has both already; the repo's pi/README.md says our Pi runs **OS Lite**, which may not. If it prints an error:

```
sudo apt update
sudo apt install -y python3-gpiozero python3-lgpio
```

(Do not use RPi.GPIO: it does not work on the Pi 5.)

### 4d. Put the code on the Pi

Option 1 (after the file is committed to the repo on branch feat/AI, where the Pi already has `~/PestBlaster`):

```
cd ~/PestBlaster
git pull
cd bench-demo/raspi-stepper
```

Option 2 (before it is in the repo): copy the file from the laptop. In PowerShell on the laptop, in the folder that holds the file:

```
scp pi_stepper_test.py <pi user>@<Pi IP>:~/
```

Then on the Pi: `cd ~`.

### 4e. Practice with no hardware (optional)

The script can run with fake pins, so you can learn the commands before wiring:

```
GPIOZERO_PIN_FACTORY=mock python3 pi_stepper_test.py
```

Nothing moves in this mode. Use it on the Pi or on any laptop with `pip install gpiozero`.

## 5. Step-by-step run order

Each step ends with a check. Do not go on if a check fails.

**Step 1. Pi alone.** Pi powered, logged in, nothing wired. Run `python3 -c "import gpiozero, lgpio; print('ok')"`.
Check: prints `ok`.

**Step 2. Shut the Pi down before wiring.** `sudo shutdown now`, wait for the green LED to stop, unplug USB-C. Fuse OUT.

**Step 3. Wire the logic side** (wires 1 to 11, and 16 to 17 if you use the home switch). Motor NOT plugged in, fuse OUT.
Check with the meter, Pi still off: no short between bottom + rail and bottom − rail (meter on Ω: not near 0 Ω).

**Step 4. Power the logic.** Plug the Pi's USB-C in. Wait for it to boot.
Check: meter between bottom + rail and bottom − rail reads 3.3 V (3.2 to 3.4).

**Step 5. Set Vref (motor still unplugged).** Fuse IN, switch ON (VMOT live). Meter between the small metal pot on the A4988 and GND.
Vref = I × 8 × Rs, with I = 1.0 A (blueprint sheet 09):

| Printed on Rs | Rs | Vref for 1.0 A |
|---|---|---|
| R100 | 0.100 Ω | 1.0 × 8 × 0.100 = **0.80 V** |
| R068 | 0.068 Ω | 1.0 × 8 × 0.068 = **0.54 V** |
| R050 | 0.050 Ω | 1.0 × 8 × 0.050 = **0.40 V** |

Turn the pot with a small screwdriver until the meter reads the value. If you already set Vref on 9 to 10 Dec with the ESP32, measure it again; it should not have changed.
Check: Vref within ±0.02 V of the value.

**Step 6. Motor in.** Switch OFF, fuse OUT. Plug the motor coils in (wires 14 and 15). Fuse IN, switch ON.

**Step 7. Start the code.** On the Pi:

```
python3 pi_stepper_test.py
```

Check: it prints `stepper test ready (Raspberry Pi)`, the help line and the home switch state. The driver starts OFF, so you can still turn the motor shaft by hand.

**Step 8. First move.** Type `f 3200` and Enter.
Check: the shaft makes exactly 1 turn forward (mark the shaft or pulley with tape), smooth, no buzz. If it buzzes and does not turn: type `o`, switch OFF, fuse OUT, swap the two wires of ONE coil, then try again.

**Step 9. Back.** `b 3200`.
Check: 1 turn the other way, back to the tape mark.

**Step 10. Disc moves** (only once the disc, belt and pulleys are on). `t 30`, then `t -30`.
Check: disc turns 30° and comes back to the same mark. Measure the angle with a protractor or a mark on the base.

**Step 11. Sweep.** `sweep`.
Check: disc turns 90° forward, then 90° back to the start mark.

**Step 12. Stop test.** `t 360`, then while it turns type `!` and Enter.
Check: the motor stops within about 0.1 s. Then turn the disc back to the mark with `t` (the printed microsteps done ÷ 44.4 = degrees it moved).

**Step 13. Home switch** (if wired). Type `s` with the switch open, then with it pressed by hand.
Check: `open (HIGH)` then `PRESSED (LOW)`.

**Step 14. Finish.** `o` (driver off), then `q`. Switch OFF, fuse OUT. `sudo shutdown now` before unplugging the Pi.

## 6. Commands

Same as stepper_test.ino, plus `q` to quit. Type the command, then Enter.

| Command | Action |
|---|---|
| `?` | help |
| `f 3200` | forward 3200 microsteps (one motor turn) |
| `b 3200` | back 3200 microsteps |
| `t 30` | turn the disc 30° forward (1333 microsteps) |
| `t -30` | turn the disc 30° back |
| `sweep` | disc 90° forward (4000 microsteps), then 90° back |
| `s` | show the home switch state |
| `o` | driver off (motor free, turn by hand) |
| `!` | stop a move in progress (type `!` then Enter while it moves) |
| `q` | quit (driver off) |

Ctrl+C also stops a move; a second Ctrl+C quits. On quit the driver is always switched off.
A command typed while the motor is still moving (other than `!`) waits and runs after the move, like the sketch.

## 7. Test record (fill in on the bench)

| Test | Expected | Pass mark | Measured | % error |
|---|---|---|---|---|
| 3.3 V rail | 3.30 V | 3.2 to 3.4 V | | |
| Vref | 0.80 / 0.54 / 0.40 V (by Rs) | ±0.02 V | | |
| `f 3200` | 1.000 motor turn (360°) | back on the tape mark | | |
| `t 30` disc | 30.0° | ±1° (proposed) | | |
| `t 360` then `t -360` | back to start | ±1° (proposed) | | |
| `t 360` time | about 17 to 20 s | measure only | | |
| `!` stop | stops at once | under 0.2 s (proposed) | | |
| A4988 temperature after 2 min | warm | can keep a finger on it 5 s | | |

The ±1° and 0.2 s pass marks are proposals for this bench test, not from the blueprint.

## 8. If something is wrong

| What you see | Likely cause | Fix |
|---|---|---|
| `ModuleNotFoundError: gpiozero` or `lgpio` | library missing | step 4c |
| `GPIO busy` / `lgpio.error` | another script holds the pins | close the other script, or reboot the Pi |
| Motor holds stiff before the script starts | the A4988 EN input has a built-in pull-down, so the driver is ON until the script sets EN high | normal; it holds but does not turn. The script switches it off at start |
| Motor buzzes, does not turn | one coil swapped, or Vref too low | swap the 2 wires of one coil (power off), check Vref |
| Motor does nothing, no hold | no 12 V on VMOT, fuse out, RST/SLP not joined, or EN not wired | check wires 8, 9, 12, fuse |
| Turns the wrong way | coil order | fine for now; note it. Later the turret code flips DIR in software |
| Skips or jerks | loose GND link (rule 3) or Pi busy | check wire 2 and 3; close other programs |
| A4988 too hot to touch | Vref too high | redo step 5 |

## 9. Note found while writing this

The ESP32 sketch `stepper_test.ino` has a mistake in `sweep`: it computes `4000 × 3200 / 16000 = 800` microsteps, which is only **18°** of the disc, not 90°. (`t` in the same sketch is right: 90 × 3200 × 5 / 360 = 4000.) The Pi code uses 4000 microsteps = 90°. If the ESP32 sketch is used again, change its sweep line to `long steps = DISC_STEPS_PER_TURN / 4;`.

## 10. Open items

1. **New Wi-Fi for the Pi:** name, password and whether it is a phone hotspot (2.4 GHz) are not known. Add it with the `nmcli` line in 4a.
2. **Pi username and IP address** for `ssh` / `scp`: not in our files.
3. **Raspberry Pi OS version** on the SD card: pi/README.md says OS Lite 64-bit; assumed Bookworm. Lite may need the `apt install` in 4c (needs internet once). Check with `cat /etc/os-release`.
4. **Pi 5 header pins 1, 9, 11, 13, 15, 16:** chosen as free from the standard Pi pinout and the blueprint. Confirm nothing (fan HAT, case, other cable) already sits on the header.
5. **Rs on the A4988** (sets Vref): read it on the board (same open item as before).
6. **Real step timing on the Pi:** Python adds overhead to the 1 ms gap; measure `t 360` with a stopwatch (test record).
7. **Code not yet run on the real Pi** (mock pins only). Step 8 is the first real test.
8. **Direction:** which way "forward" turns the disc (seen from above) is not recorded yet. Write it down at step 10.

## 11. Check on the bench first (before any power)

1. Pi header pin 1 is the inner-row corner pin farthest from the USB ports (section 3a), and your 3.3 V jumper is on pin 1, **not pin 2 or 4 (5 V)**.
2. Pi GND (pin 9) is linked to the bottom − rail, and the bottom − rail is linked to the top − rail (battery −).
3. VDD (f12) goes to the 3.3 V rail, and nothing on the 3.3 V rail comes from the ESP32 any more.
4. The only wire in the VMOT column is the 12 V feed (+ the capacitor), and the fuse is OUT while wiring.
5. Motor unplugged until Vref is set.
