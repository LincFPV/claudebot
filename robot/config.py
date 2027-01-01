"""Settings: defaults, validation, and the plain-text file on the SD card."""

import json
import os
import re

CONFIG_PATH = os.environ.get("CLAUDEBOT_CONFIG", "/etc/claudebot/config.json")
PORTS = ("A", "B", "C", "D")
ROLES = ("left", "right", "other", "none")

# GPIO pins the Build HAT itself needs (22 is its BOOT0 line, used for firmware loading).
HAT_PINS = {0, 1, 4, 14, 15, 16, 17, 22}
# GPIO pins the stepper body uses: gyro, camera servos, the two motor driver boards, then the screen.
STEPPER_PINS = {2, 3, 17, 27, 5, 6, 13, 19, 12, 16, 20, 21, 4, 7, 8, 9, 10, 11, 18, 22, 25}

# lego: Build HAT and LEGO motors (v1). steppers: two small stepper motors (v2).
BODIES = ("steppers", "lego")

DEFAULTS = {
    "CLAUDE_MODEL": "",
    "MAX_TURNS": 60,
    "ROBOT_DESCRIPTION": "",
    "BODY": "steppers",
    "WHEEL_MM": 72,
    "WHEEL_GAP_MM": 118,
    "REVERSE_WHEELS": "right",
    "GYRO": "on",
    "SERVOS": "on",
    "PAN_CENTRE": 0,
    "TILT_CENTRE": 0,
    "REVERSE_SERVOS": "",
    "SCREEN": "on",
    "SCREEN_FLIP": "off",
    "RADIO": "on",
    "MESH": "on",
    "MESH_OWNER": "",
    "MOTOR_A": "left",
    "MOTOR_B": "right",
    "MOTOR_C": "left",
    "MOTOR_D": "right",
    "REVERSE_MOTORS": "A,C",
    "MAX_SPEED": 90,
    "MAX_MOVE_SECONDS": 20,
    "CAMERA_ROTATE": 0,
    "ULTRASONIC": "off",
    "ULTRASONIC_TRIG_PIN": 23,
    "ULTRASONIC_ECHO_PIN": 24,
    "STOP_DISTANCE_CM": 20,
    "AUTO_UPDATE": "on",
}

RANGES = {
    "MAX_TURNS": (1, 1000),
    "WHEEL_MM": (20, 200),
    "WHEEL_GAP_MM": (40, 400),
    "PAN_CENTRE": (-45, 45),
    "TILT_CENTRE": (-45, 45),
    "MAX_SPEED": (10, 100),
    "MAX_MOVE_SECONDS": (1, 60),
    "ULTRASONIC_TRIG_PIN": (2, 27),
    "ULTRASONIC_ECHO_PIN": (2, 27),
    "STOP_DISTANCE_CM": (5, 200),
}


def _names(text, allowed, key, problems):
    """Tidy a comma-separated list, dropping anything that isn't allowed."""
    names = [n.strip().lower() for n in text.split(",") if n.strip()]
    if any(n not in allowed for n in names):
        problems.append(f"{key} can only list {' and '.join(allowed)}")
    return ",".join(sorted(set(names) & set(allowed)))


def validate(raw):
    """Return (settings, problems). A bad value falls back to its default."""
    cfg, problems = dict(DEFAULTS), []
    for key, default in DEFAULTS.items():
        if key not in raw or raw[key] in ("", None):
            if key.startswith("REVERSE_") and key in raw:
                cfg[key] = ""
            continue
        value = raw[key]
        if isinstance(default, int):
            try:
                value = int(str(value).strip())
            except ValueError:
                problems.append(f"{key} must be a whole number, so I used {default}")
                continue
            low, high = RANGES.get(key, (None, None))
            if low is not None and not low <= value <= high:
                problems.append(f"{key} must be between {low} and {high}, so I used {default}")
                continue
        else:
            value = str(value).strip()
        cfg[key] = value

    if cfg["CAMERA_ROTATE"] not in (0, 90, 180, 270):
        problems.append("CAMERA_ROTATE must be 0, 90, 180 or 270, so I used 0")
        cfg["CAMERA_ROTATE"] = 0

    for port in PORTS:
        key = f"MOTOR_{port}"
        cfg[key] = cfg[key].lower()
        if cfg[key] not in ROLES:
            problems.append(f"{key} must be left, right, other or none, so I used other")
            cfg[key] = "other"

    reverse = [p.strip().upper() for p in cfg["REVERSE_MOTORS"].split(",") if p.strip()]
    if any(p not in PORTS for p in reverse):
        problems.append("REVERSE_MOTORS must be a list of ports such as A,C")
        reverse = [p for p in reverse if p in PORTS]
    cfg["REVERSE_MOTORS"] = ",".join(sorted(set(reverse)))

    cfg["BODY"] = cfg["BODY"].lower()
    if cfg["BODY"] not in BODIES:
        problems.append("BODY must be steppers or lego, so I used steppers")
        cfg["BODY"] = "steppers"
    cfg["REVERSE_WHEELS"] = _names(cfg["REVERSE_WHEELS"], ("left", "right"),
                                   "REVERSE_WHEELS", problems)
    cfg["REVERSE_SERVOS"] = _names(cfg["REVERSE_SERVOS"], ("pan", "tilt"),
                                   "REVERSE_SERVOS", problems)
    cfg["MESH_OWNER"] = cfg["MESH_OWNER"].lower()
    if cfg["MESH_OWNER"] and not re.fullmatch(r"![0-9a-f]{8}", cfg["MESH_OWNER"]):
        problems.append("MESH_OWNER must be a node ID such as !a1b2c3d4")
        cfg["MESH_OWNER"] = ""
    for key in ("ULTRASONIC", "GYRO", "SERVOS", "SCREEN", "SCREEN_FLIP", "RADIO", "MESH",
                "AUTO_UPDATE"):
        cfg[key] = "on" if cfg[key].lower() in ("on", "yes", "true", "1") else "off"
    if cfg["ULTRASONIC"] == "on":
        pins = (cfg["ULTRASONIC_TRIG_PIN"], cfg["ULTRASONIC_ECHO_PIN"])
        taken = HAT_PINS if cfg["BODY"] == "lego" else STEPPER_PINS
        if pins[0] == pins[1] or any(p in taken for p in pins):
            problems.append("The ultrasonic pins clash with each other or with the motor pins, "
                            "so the sensor is off. GPIO23 and GPIO24 are safe choices")
            cfg["ULTRASONIC"] = "off"
    return cfg, problems


def load(path=None):
    """Read the saved settings, using defaults for anything missing."""
    try:
        with open(path or CONFIG_PATH, encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, ValueError):
        raw = {}
    return validate(raw)[0]


def save(cfg, path=None):
    """Write settings in one step so a power cut can't leave half a file."""
    path = path or CONFIG_PATH
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def parse_text(text):
    """Parse KEY=value lines. Values are literal, so passwords may contain # or =."""
    values = {}
    for line in text.lstrip("\ufeff").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] == '"':
            value = value[1:-1]
        values[key.strip().upper()] = value
    return values
