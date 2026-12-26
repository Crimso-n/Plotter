#!/usr/bin/env python3
"""Turn Marlin's official 'BigTreeTech SKR Mini E3 3.0' Ender-3 example config
into the A3 pen plotter config.  Usage: make_config.py <Configuration.h> <Configuration_adv.h>
Every change is listed below so it is easy to tweak and re-run."""
import re, sys

def patch(path, sets, unsets):
    s = open(path).read()
    for name, val in sets.items():
        pat = re.compile(r'^([ \t]*)(?://)?[ \t]*#define[ \t]+' + name + r'\b.*$', re.M)
        if not pat.search(s):
            sys.exit(f'{path}: {name} not found')
        s = pat.sub(lambda m: f'{m.group(1)}#define {name} {val}'.rstrip(), s, count=1)
    for name in unsets:
        pat = re.compile(r'^([ \t]*)#define[ \t]+' + name + r'\b', re.M)
        if not pat.search(s):
            sys.exit(f'{path}: {name} not defined, nothing to disable')
        s = pat.sub(lambda m: f'{m.group(1)}//#define {name}', s)
    open(path, 'w').write(s)

cfg, adv = sys.argv[1], sys.argv[2]

patch(cfg, {
    'STRING_CONFIG_H_AUTHOR': '"(Pen plotter, A3)"',
    'CUSTOM_MACHINE_NAME': '"A3 Pen Plotter"',
    'MOTHERBOARD': 'BOARD_BTT_SKR_MINI_E3_V3_0',
    'SERIAL_PORT': '2',        # TFT header UART -> XIAO ESP32-S3 (ESP3D, Wi-Fi)
    'SERIAL_PORT_2': '-1',     # USB
    'BAUDRATE': '115200',
    'EXTRUDERS': '0',
    'TEMP_SENSOR_0': '0',
    'TEMP_SENSOR_BED': '0',
    # GT2 belt, 20T pulley, 1.8 deg motor, 1/16 microstepping -> 80 steps/mm
    'DEFAULT_AXIS_STEPS_PER_UNIT': '{ 80, 80 }',
    'DEFAULT_MAX_FEEDRATE': '{ 150, 150 }',
    'DEFAULT_MAX_ACCELERATION': '{ 1500, 1500 }',
    'DEFAULT_ACCELERATION': '800',
    'DEFAULT_TRAVEL_ACCELERATION': '1200',
    # Microswitches wired NC between SIG and GND: pressed = open = HIGH
    'X_MIN_ENDSTOP_INVERTING': 'false',
    'Y_MIN_ENDSTOP_INVERTING': 'false',
    'INVERT_X_DIR': 'false',   # flip if an axis moves the wrong way
    'INVERT_Y_DIR': 'false',
    # Sheet frame from the Drawing Robot app: X0 Y0 = the paper's front left corner,
    # pen rack at negative X (slots around X -23). Endstops sit at the MIN positions.
    'X_BED_SIZE': '427',
    'Y_BED_SIZE': '303',
    'X_MIN_POS': '-29',
    'Y_MIN_POS': '-6',
    'X_MAX_POS': 'X_BED_SIZE',
    'Y_MAX_POS': 'Y_BED_SIZE',
    'HOMING_FEEDRATE_MM_M': '{ (40*60), (40*60) }',
    'NUM_SERVOS': '1',         # MG90S pen lift on the Z-PROBE header (PA1): M280 P0 S<angle>
}, [
    'Z_DRIVER_TYPE', 'E0_DRIVER_TYPE', 'USE_ZMIN_PLUG', 'Z_MIN_ENDSTOP_INVERTING',
    'Z_MAX_POS', 'INVERT_Z_DIR', 'Z_MIN_POS',
    'PIDTEMP', 'PIDTEMPBED', 'PREVENT_COLD_EXTRUSION', 'EXTRUDE_MINTEMP',
    'THERMAL_PROTECTION_HOTENDS', 'THERMAL_PROTECTION_BED',
    'THERMAL_PROTECTION_CHAMBER', 'THERMAL_PROTECTION_COOLER',
    'CR10_STOCKDISPLAY', 'LCD_BED_LEVELING', 'NOZZLE_PARK_FEATURE', 'SPEAKER',
    'SHOW_BOOTSCREEN', 'SHOW_CUSTOM_BOOTSCREEN', 'CUSTOM_STATUS_SCREEN_IMAGE',
    'MESH_BED_LEVELING', 'LCD_BED_TRAMMING',
])

patch(adv, {
    'X_CURRENT': '800',        # mA RMS. STEPPERONLINE E-series NEMA 17; raise if steps are skipped
    'Y_CURRENT': '800',
    'BUFSIZE': '16',           # more queued commands = smoother short hatch strokes
    'RX_BUFFER_SIZE': '1024',  # larger serial buffer for streaming over USB / ESP3D
    'HOMING_BUMP_MM': '{ 5, 5 }',
    'HOMING_BUMP_DIVISOR': '{ 2, 2 }',
    'AXIS_RELATIVE_MODES': '{ false, false }',
}, [
    'BABYSTEPPING', 'LIN_ADVANCE', 'ADVANCED_PAUSE_FEATURE',  # Z / extruder only
])
print('Plotter config written.')
