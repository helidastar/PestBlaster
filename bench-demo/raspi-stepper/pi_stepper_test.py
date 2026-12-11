#!/usr/bin/env python3
"""pi_stepper_test.py - turntable stepper test run from the Raspberry Pi 5.

Same job and same commands as bench-demo/stepper-test/stepper_test.ino,
but the Raspberry Pi drives the A4988 instead of the ESP32.
Written 11 Dec 2026. Not yet run on the Pi (checked on a laptop with
gpiozero's mock pins only).

Wiring (see README.md in this folder, section 3):
  A4988 STEP  -> Pi GPIO17 (header pin 11)
  A4988 DIR   -> Pi GPIO27 (header pin 13)
  A4988 EN    -> Pi GPIO22 (header pin 15)   LOW = driver on, HIGH = off
  Home switch -> Pi GPIO23 (header pin 16), other switch leg to GND (pressed = LOW)
  A4988 VDD, MS1, MS2, MS3 -> Pi 3.3 V (header pin 1)  = 1/16 microstep
  A4988 GND (logic) -> Pi GND (header pin 9)

Run on the Pi:   python3 pi_stepper_test.py
Commands (type, then press Enter):
  f N     move the motor N microsteps forward (f 3200 = 1 motor turn)
  b N     move the motor N microsteps back
  t DEG   turn the DISC by DEG degrees (forward if positive, back if negative)
  sweep   turn the disc 90 deg forward, then 90 deg back
  s       show the home switch state
  o       driver off (motor free, you can turn it by hand)
  !       stop a move in progress (type ! then Enter while it moves)
  ?       show this help
  q       quit (driver off)
Ctrl+C also stops a move; a second Ctrl+C quits.
"""

import select
import sys
import time

from gpiozero import Button, DigitalOutputDevice

# ---- pins (BCM GPIO numbers, not header pin numbers) ----
PIN_STEP = 17   # header pin 11
PIN_DIR = 27    # header pin 13
PIN_EN = 22     # header pin 15
PIN_HOME = 23   # header pin 16

# ---- numbers kept the same as stepper_test.ino ----
MOTOR_STEPS_PER_REV = 3200     # 200 full steps x 16 microsteps
BELT_RATIO = 5                 # 80-tooth pulley / 16-tooth pulley
DISC_STEPS_PER_TURN = MOTOR_STEPS_PER_REV * BELT_RATIO   # 16000
STEP_GAP_S = 0.001             # 1 ms between steps: slow and safe for a first test
PULSE_S = 0.000005             # STEP high time; the A4988 needs at least 1 us
CHECK_EVERY = 50               # look for "!" every 50 steps

step_pin = DigitalOutputDevice(PIN_STEP, initial_value=False)
dir_pin = DigitalOutputDevice(PIN_DIR, initial_value=False)
# EN is "active low": on() puts the pin LOW = driver on.
en_pin = DigitalOutputDevice(PIN_EN, active_high=False, initial_value=False)  # start OFF
home = Button(PIN_HOME, pull_up=True, bounce_time=None)   # pressed = LOW

stopped = False   # True when the last move was stopped early
waiting = []   # commands typed while the motor was moving; run after the move


def show_help():
    print("Commands: f N | b N | t DEG | sweep | s | o | ! | ? | q")


def driver_enable(on):
    if on:
        en_pin.on()     # EN LOW
    else:
        en_pin.off()    # EN HIGH


def stop_requested():
    """True if the user typed a line starting with '!' while the motor moves."""
    ready, _, _ = select.select([sys.stdin], [], [], 0)
    if ready:
        line = sys.stdin.readline()
        if line == "":
            return False               # input closed
        if line.strip().startswith("!"):
            return True
        if line.strip():
            waiting.append(line)       # keep it, run it after this move
            print("(moving; '%s' will run after this move. Type ! to stop)" % line.strip())
    return False


def move_motor(n):
    """Move the motor n microsteps (sign = direction). Returns steps done."""
    global stopped
    stopped = False
    if n == 0:
        return 0
    dir_pin.value = n > 0          # DIR HIGH = forward, as in the sketch
    driver_enable(True)
    time.sleep(0.001)              # let DIR and EN settle before the first step
    count = abs(n)
    done = 0
    try:
        for i in range(count):
            step_pin.on()
            time.sleep(PULSE_S)
            step_pin.off()
            time.sleep(STEP_GAP_S)
            done += 1
            if i % CHECK_EVERY == 0 and stop_requested():
                print("stopped by ! after %d of %d microsteps" % (done, count))
                stopped = True
                return done
    except KeyboardInterrupt:
        print("\nstopped by Ctrl+C after %d of %d microsteps" % (done, count))
        stopped = True
    return done


def show_home():
    if home.is_pressed:
        print("home switch: PRESSED (LOW)")
    else:
        print("home switch: open (HIGH)")


def disc_deg_to_steps(deg):
    # 1 disc degree = 16000 / 360 = 44.44 microsteps
    return int(deg * DISC_STEPS_PER_TURN / 360.0)


def read_number(parts):
    if len(parts) < 2:
        return None
    try:
        return int(float(parts[1]))
    except ValueError:
        return None


def handle(line):
    """Run one command. Returns False when the user wants to quit."""
    line = line.strip()
    if not line:
        return True
    parts = line.split()
    # also accept "f3200" with no space, like the sketch
    if len(parts) == 1 and parts[0][0] in "fbt" and len(parts[0]) > 1 and parts[0] != "sweep":
        parts = [parts[0][0], parts[0][1:]]
    cmd = parts[0].lower()

    if cmd == "sweep":
        quarter = DISC_STEPS_PER_TURN // 4          # 90 deg of the disc = 4000 microsteps
        print("sweep: 90 deg forward (%d microsteps)" % quarter)
        done = move_motor(quarter)
        if stopped:
            print("sweep stopped; disc left %d microsteps forward of where it began" % done)
            return True
        print("sweep: 90 deg back")
        move_motor(-done)
        print("sweep done")
    elif cmd in ("f", "b"):
        n = read_number(parts)
        if n is None or n < 0:
            print("give a positive number, e.g. %s 3200" % cmd)
            return True
        word = "forward" if cmd == "f" else "back"
        print("%s %d microsteps" % (word, n))
        move_motor(n if cmd == "f" else -n)
    elif cmd == "t":
        deg = read_number(parts)
        if deg is None:
            print("give degrees, e.g. t 30 or t -30")
            return True
        steps = disc_deg_to_steps(deg)
        print("disc turn %d deg = %d microsteps" % (deg, steps))
        move_motor(steps)
    elif cmd == "s":
        show_home()
    elif cmd == "o":
        driver_enable(False)
        print("driver off")
    elif cmd == "!":
        pass                                  # nothing is moving
    elif cmd == "?":
        show_help()
    elif cmd == "q":
        return False
    else:
        print("unknown command")
        show_help()
    return True


def main():
    driver_enable(False)                      # nothing moves at start
    print("stepper test ready (Raspberry Pi)")
    show_help()
    show_home()
    try:
        while True:
            if waiting:
                line = waiting.pop(0)
            else:
                print("> ", end="", flush=True)
                line = sys.stdin.readline()
                if line == "":          # input closed
                    break
            if not handle(line):
                break
    except KeyboardInterrupt:
        print()
    finally:
        driver_enable(False)
        step_pin.off()
        print("driver off, bye")


if __name__ == "__main__":
    main()
