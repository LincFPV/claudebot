"""Listening with a USB software radio (RTL-SDR). It can only receive, never transmit."""

import csv
import glob
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading

LOWEST, HIGHEST = 25, 1750      # MHz the tuner covers
WIDEST = 300                    # MHz in one scan
COLUMNS = 900
CHART = (1000, 620)
LEFT, TOP, BOTTOM = 70, 60, 50  # chart margins
USB_IDS = {("0bda", "2832"), ("0bda", "2838")}


class RadioError(Exception):
    """The radio couldn't do that."""


def plugged_in():
    for path in glob.glob("/sys/bus/usb/devices/*/idVendor"):
        try:
            with open(path, encoding="ascii") as v:
                with open(path.replace("idVendor", "idProduct"), encoding="ascii") as p:
                    if (v.read().strip(), p.read().strip()) in USB_IDS:
                        return True
        except OSError:
            continue
    return False


class Radio:
    """One job at a time, because the receiver can only be tuned to one place."""

    def __init__(self):
        self._busy = threading.Lock()

    def _run(self, cmd, seconds):
        if not shutil.which(cmd[0]):
            raise RadioError(f"{cmd[0]} isn't installed on this robot")
        if not self._busy.acquire(blocking=False):
            raise RadioError("The radio is already listening to something. Try again shortly")
        try:
            done = subprocess.run(cmd, capture_output=True, text=True, errors="replace",
                                  timeout=seconds + 25, check=False)
        except subprocess.TimeoutExpired:
            raise RadioError("The radio stopped answering. Unplug it and plug it back in") from None
        finally:
            self._busy.release()
        words = done.stderr.lower()
        if re.search(r"no supported (rtlsdr )?device", words):
            raise RadioError("The SDR isn't plugged in")
        if "usb_claim_interface" in words or "failed to open" in words:
            raise RadioError("The SDR is being used by something else, or needs replugging")
        return done

    # ---- spectrum ----------------------------------------------------------------------------

    def scan(self, start_mhz, stop_mhz, seconds=10):
        """Return (JPEG chart, strongest signals)."""
        start, stop = float(start_mhz), float(stop_mhz)
        seconds = max(2, min(60, int(seconds)))
        if not LOWEST <= start < stop <= HIGHEST:
            raise RadioError(f"Choose a range between {LOWEST} and {HIGHEST} MHz, low number first")
        if not 0.1 <= stop - start <= WIDEST:
            raise RadioError(f"One scan can cover 0.1 to {WIDEST} MHz")
        width = max(1000, int((stop - start) * 1e6 / COLUMNS))
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "scan.csv")
            done = self._run(["rtl_power", "-f", f"{int(start * 1e6)}:{int(stop * 1e6)}:{width}",
                              "-i", str(max(1, round((stop - start) / 100))),
                              "-e", str(seconds), path], seconds)
            try:
                with open(path, encoding="ascii") as f:
                    rows = parse_power(f)
            except OSError:
                rows = []
        if not rows:
            raise RadioError(f"The scan gave no data. {done.stderr.strip()[-200:]}".strip())
        return draw(rows, start, stop), strongest(rows, start, stop)

    # ---- decoders ------------------------------------------------------------------------------

    def sensors(self, seconds=45, mhz=433.92):
        """Weather stations, thermometers and similar gadgets that broadcast nearby."""
        seconds = max(5, min(120, int(seconds)))
        done = self._run(["rtl_433", "-f", str(int(float(mhz) * 1e6)), "-F", "json",
                          "-T", str(seconds)], seconds)
        found = {}
        for line in done.stdout.splitlines():
            try:
                item = json.loads(line)
            except ValueError:
                continue
            if isinstance(item, dict) and "model" in item:
                key = (item["model"], str(item.get("id")), str(item.get("channel")))
                item["times_heard"] = found.get(key, {}).get("times_heard", 0) + 1
                found[key] = item
        return list(found.values())[:40]

    def planes(self, seconds=20):
        """Aircraft broadcasting their position nearby."""
        seconds = max(5, min(60, int(seconds)))
        with tempfile.TemporaryDirectory() as tmp:
            done = self._run(["timeout", "-s", "INT", str(seconds), "dump1090-mutability",
                              "--quiet", "--write-json", tmp, "--write-json-every", "1"], seconds)
            try:
                with open(os.path.join(tmp, "aircraft.json"), encoding="utf-8") as f:
                    seen = json.load(f).get("aircraft", [])
            except (OSError, ValueError):
                raise RadioError("No plane data came back. "
                                 f"{done.stderr.strip()[-200:]}".strip()) from None
        names = {"hex": "id", "flight": "flight", "altitude": "altitude_ft", "speed": "speed_kt",
                 "track": "heading", "lat": "lat", "lon": "lon"}
        planes = [{new: str(p[old]).strip() if old == "flight" else p[old]
                   for old, new in names.items() if old in p} for p in seen]
        return sorted(planes, key=lambda p: "flight" not in p)[:40]


def parse_power(lines):
    """Turn rtl_power's CSV into [{MHz: dB}], one entry per moment."""
    sweeps, order = {}, []
    for row in csv.reader(lines):
        try:
            when, low, step = row[0] + row[1], float(row[2]), float(row[4])
            levels = [float(v) for v in row[6:]]
        except (IndexError, ValueError):
            continue
        if when not in sweeps:
            sweeps[when] = {}
            order.append(when)
        for i, level in enumerate(levels):
            if level == level and abs(level) != float("inf"):
                sweeps[when][(low + i * step) / 1e6] = level
    return [sweeps[w] for w in order if sweeps[w]]


def _columns(sweep, start, stop, count):
    """Loudest level in each of `count` equal slices, with gaps filled from the left."""
    out = [None] * count
    for mhz, level in sweep.items():
        i = int((mhz - start) / (stop - start) * count)
        if 0 <= i < count and (out[i] is None or level > out[i]):
            out[i] = level
    known = next((v for v in out if v is not None), 0)
    for i, value in enumerate(out):
        known = out[i] = known if value is None else value
    return out


def strongest(rows, start, stop, count=12):
    """The clearest signals: frequency and how far they stand above the background."""
    cells = 600
    lines = [_columns(r, start, stop, cells) for r in rows]
    average = [sum(col) / len(col) for col in zip(*lines)]
    peak = [max(col) for col in zip(*lines)]
    floor = sorted(average)[cells // 2]
    found = []
    for i in sorted(range(cells), key=lambda n: -peak[n]):
        if peak[i] - floor < 6 or len(found) == count:
            break
        if all(abs(i - j) > 5 for j in found):
            found.append(i)
    def middle(i):
        """Centre of the signal, since a wide one fills several cells."""
        low = high = i
        while low > 0 and peak[low - 1] > peak[i] - 3:
            low -= 1
        while high < cells - 1 and peak[high + 1] > peak[i] - 3:
            high += 1
        return start + ((low + high) / 2 + 0.5) * (stop - start) / cells

    return [{"mhz": round(middle(i), 3),
             "db_above_background": round(peak[i] - floor, 1),
             "steady": average[i] - floor > (peak[i] - floor) * 0.6} for i in found]


def draw(rows, start, stop):
    """A chart: signal strength on top, and the same thing over time underneath."""
    from PIL import Image, ImageDraw, ImageFont
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 17)
    except OSError:
        font = ImageFont.load_default()
    width, height = CHART
    wide = width - LEFT - 20
    lines = [_columns(r, start, stop, wide) for r in rows]
    levels = sorted(v for line in lines for v in line)
    low, high = levels[len(levels) // 20], max(levels[-1], levels[len(levels) // 20] + 10)

    image = Image.new("RGB", CHART, (16, 20, 28))
    pen = ImageDraw.Draw(image)
    pen.text((LEFT, 14), f"{start:g} to {stop:g} MHz, {len(rows)} sweeps. "
                         "Top: strongest seen. Bottom: over time, newest last", font=font,
             fill=(225, 230, 235))
    graph = 230
    pen.rectangle((LEFT, TOP, LEFT + wide, TOP + graph), outline=(70, 80, 95))
    for share in (0, 0.5, 1):
        y = TOP + graph - share * graph
        pen.text((8, y - 9), f"{low + share * (high - low):.0f} dB", font=font, fill=(150, 160, 170))
    peak = [max(col) for col in zip(*lines)]
    pen.line([(LEFT + x, TOP + graph - max(0, min(1, (v - low) / (high - low))) * graph)
              for x, v in enumerate(peak)], fill=(90, 210, 150), width=2)

    fall = Image.new("RGB", (wide, len(lines)))
    fall.putdata([_colour((v - low) / (high - low)) for line in lines for v in line])
    top = TOP + graph + 14
    fall = fall.resize((wide, height - BOTTOM - top), Image.NEAREST)
    image.paste(fall, (LEFT, top))
    for i in range(6):
        x = LEFT + wide * i / 5
        pen.line((x, height - BOTTOM, x, height - BOTTOM + 6), fill=(150, 160, 170))
        label = f"{start + (stop - start) * i / 5:.4g}" if stop - start > 2 else \
            f"{start + (stop - start) * i / 5:.3f}"
        pen.text((x - 22, height - BOTTOM + 10), label, font=font, fill=(200, 205, 212))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=88)
    return out.getvalue()


def _colour(share):
    """Dark blue for quiet, through orange, to near white for strong."""
    stops = ((12, 16, 48), (60, 40, 140), (190, 60, 90), (250, 160, 50), (255, 250, 210))
    place = max(0.0, min(0.9999, share)) * (len(stops) - 1)
    i = int(place)
    return tuple(int(a + (b - a) * (place - i)) for a, b in zip(stops[i], stops[i + 1]))
