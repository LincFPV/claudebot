"""Settings: defaults, validation, and the plain-text file on the SD card."""

import json
import os

CONFIG_PATH = os.environ.get("CLAUDEBOT_CONFIG", "/etc/claudebot/config.json")
PORTS = ("A", "B", "C", "D")
ROLES = ("left", "right", "other", "none")

# GPIO pins the Build HAT itself needs (22 is its BOOT0 line, used for firmware loading).
HAT_PINS = {0, 1, 4, 14, 15, 16, 17, 22}

DEFAULTS = {
    "CLAUDE_MODEL": "",
    "MAX_TURNS": 60,
    "ROBOT_DESCRIPTION": "",
    "MOTOR_A": "left",
    "MOTOR_B": "right",
    "MOTOR_C": "left",
    "MOTOR_D": "right",
    "REVERSE_MOTORS": "A,C",
    "MAX_SPEED": 60,
    "MAX_MOVE_SECONDS": 10,
    "CAMERA_ROTATE": 0,
    "ULTRASONIC": "off",
    "ULTRASONIC_TRIG_PIN": 23,
    "ULTRASONIC_ECHO_PIN": 24,
    "STOP_DISTANCE_CM": 20,
}

RANGES = {
    "MAX_TURNS": (1, 1000),
    "MAX_SPEED": (10, 100),
    "MAX_MOVE_SECONDS": (1, 60),
    "ULTRASONIC_TRIG_PIN": (2, 27),
    "ULTRASONIC_ECHO_PIN": (2, 27),
    "STOP_DISTANCE_CM": (5, 200),
}


def validate(raw):
    """Return (settings, problems). A bad value falls back to its default."""
    cfg, problems = dict(DEFAULTS), []
    for key, default in DEFAULTS.items():
        if key not in raw or raw[key] in ("", None):
            if key in ("REVERSE_MOTORS",) and key in raw:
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

    cfg["ULTRASONIC"] = "on" if cfg["ULTRASONIC"].lower() in ("on", "yes", "true", "1") else "off"
    if cfg["ULTRASONIC"] == "on":
        pins = (cfg["ULTRASONIC_TRIG_PIN"], cfg["ULTRASONIC_ECHO_PIN"])
        if pins[0] == pins[1] or any(p in HAT_PINS for p in pins):
            problems.append("The ultrasonic pins clash with each other or with the Build HAT, "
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
