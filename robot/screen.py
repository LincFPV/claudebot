"""A small e-paper screen: Waveshare 2.13 inch HAT, black and white, V4.

It keeps its picture with no power, but each change takes about two seconds and flashes, and
changing it constantly wears it out. So only the newest message is drawn, with a pause between.

The start-up commands follow Waveshare's own V4 driver (epd2in13_V4.py). Its
notice is in THIRD_PARTY.md.
"""

import logging
import socket
import threading
import time

log = logging.getLogger("claudebot.screen")

WIDTH, HEIGHT = 250, 122        # as mounted, long side across
MIN_GAP = 180                   # seconds between pictures, as Waveshare recommends
WIFI_PATIENCE = 45              # seconds the first picture waits for a network address
REDRAW_AFTER = 20 * 3600        # it should be refreshed at least once a day
BUSY_LIMIT = 8
TEXT_LIMIT = 110
FACES = ("happy", "thinking", "curious", "surprised", "sad", "sleepy")

# GPIO numbers. Reset and busy differ from Waveshare's, whose choices clash with other parts.
RESET_PIN, BUSY_PIN, DC_PIN, POWER_PIN = 22, 4, 25, 18


class ScreenError(Exception):
    """The screen couldn't do that."""


class LgpioPanel:
    """Talks to the screen over SPI."""

    def __init__(self):
        import lgpio
        self._lg = lgpio
        self._chip = lgpio.gpiochip_open(0)
        lgpio.gpio_claim_output(self._chip, POWER_PIN, 1)
        lgpio.gpio_claim_output(self._chip, RESET_PIN, 1)
        lgpio.gpio_claim_output(self._chip, DC_PIN, 0)
        lgpio.gpio_claim_input(self._chip, BUSY_PIN, lgpio.SET_PULL_UP)   # reads busy if unplugged
        self._spi = lgpio.spi_open(0, 0, 2_000_000, 0)

    def command(self, code, *data):
        self._lg.gpio_write(self._chip, DC_PIN, 0)
        self._lg.spi_write(self._spi, bytes([code]))
        if data:
            self.data(bytes(data))

    def data(self, block):
        self._lg.gpio_write(self._chip, DC_PIN, 1)
        # In small pieces, because each one briefly holds up everything else, even motor steps.
        for i in range(0, len(block), 64):
            self._lg.spi_write(self._spi, block[i:i + 64])

    def reset(self):
        for level, pause in ((1, 0.02), (0, 0.002), (1, 0.02)):
            self._lg.gpio_write(self._chip, RESET_PIN, level)
            time.sleep(pause)

    def wait(self):
        end = time.monotonic() + BUSY_LIMIT
        while self._lg.gpio_read(self._chip, BUSY_PIN):
            if time.monotonic() > end:
                raise ScreenError("The screen isn't answering. Check its wires, or turn it off in Settings")
            time.sleep(0.01)


def show(panel, picture):
    """Send one full picture, then put the panel to sleep, which protects it."""
    tall, wide = WIDTH, HEIGHT      # the panel itself is upright
    panel.reset()
    panel.wait()
    panel.command(0x12)                                 # restart its controller
    panel.wait()
    panel.command(0x01, 0xF9, 0x00, 0x00)               # 250 lines
    panel.command(0x11, 0x03)                           # fill left to right, then down
    panel.command(0x44, 0, (wide - 1) >> 3)
    panel.command(0x45, 0, 0, (tall - 1) & 0xFF, 0)
    panel.command(0x4E, 0)
    panel.command(0x4F, 0, 0)
    panel.command(0x3C, 0x05)                           # border
    panel.command(0x21, 0x00, 0x80)
    panel.command(0x18, 0x80)                           # use its own thermometer
    panel.wait()
    panel.command(0x24)
    panel.data(picture.rotate(90, expand=True).tobytes())
    panel.command(0x22, 0xF7)
    panel.command(0x20)                                 # draw it
    panel.wait()
    panel.command(0x10, 0x01)                           # deep sleep


class Screen:
    """Remembers what to show and draws it when the panel is ready for another picture."""

    def __init__(self, flip=False, panel=None, address=None, gap=MIN_GAP, moving=None):
        self._panel = panel or LgpioPanel()
        self._flip, self._gap = flip, gap
        self._address = address or my_address
        self._moving = moving or (lambda: False)
        self._want = ("sleepy", "Waking up")
        self._change = threading.Condition()
        self._drawn, self._when = None, 0.0
        self.problem = None
        threading.Thread(target=self._loop, daemon=True).start()

    def set(self, face, text):
        if face not in FACES:
            raise ScreenError(f"face must be one of {', '.join(FACES)}")
        with self._change:
            self._want = (face, " ".join(str(text).split())[:TEXT_LIMIT])
            self._change.notify()
        rest = self._when + self._gap - time.monotonic() if self._drawn else 0
        return {"accepted": True, "appears_in_seconds": max(3, round(rest))}

    def _loop(self):
        started = time.monotonic()
        while True:
            want, now = (*self._want, self._address()), time.monotonic()
            if self._drawn is None:
                # The first picture should say where the control page is, so give Wi-Fi a chance.
                ready = want[2] or now - started > WIFI_PATIENCE
            else:
                ready = now - self._when >= (REDRAW_AFTER if want == self._drawn else self._gap)
            if not ready or self._moving():     # drawing could make the wheels miss a step
                with self._change:
                    self._change.wait(min(1, self._gap))
                continue
            try:
                picture = draw(*want)
                show(self._panel, picture.rotate(180) if self._flip else picture)
                self.problem = None
            except Exception as exc:
                log.warning("Screen: %s", exc)
                self.problem = str(exc)
            self._drawn, self._when = want, time.monotonic()


def my_address():
    """This robot's address on the network. Nothing is sent: it only asks which way out it'd use."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))
            return s.getsockname()[0]
    except OSError:
        return ""


def _font(size, bold=False):
    from PIL import ImageFont
    try:
        return ImageFont.truetype(f"DejaVuSans{'-Bold' if bold else ''}.ttf", size)
    except OSError:
        return ImageFont.load_default()


def _wrap(pen, text, font, width, lines):
    """Break text into lines that fit, or return None if it needs more than `lines`."""
    out, line = [], ""
    for word in text.split():
        while pen.textlength(word, font=font) > width:      # one very long word
            cut = len(word)
            while pen.textlength(word[:cut], font=font) > width:
                cut -= 1
            if line:
                out.append(line)
                line = ""
            out.append(word[:cut])
            word = word[cut:]
        longer = f"{line} {word}".strip()
        if pen.textlength(longer, font=font) <= width:
            line = longer
        else:
            out.append(line)
            line = word
    if line:
        out.append(line)
    return out if len(out) <= lines else None


def draw(face, text, address):
    """The whole picture: a face, a few words, and where to find the control page."""
    from PIL import Image, ImageDraw
    image = Image.new("1", (WIDTH, HEIGHT), 255)
    pen = ImageDraw.Draw(image)
    pen.fontmode = "1"      # letters shaped for pure black and white, so thin strokes survive
    _face(pen, face, 8, 8, 84)
    for size in (22, 18, 15, 12):
        font, step = _font(size, bold=size > 15), int(size * 1.2)
        lines = _wrap(pen, text, font, WIDTH - 110, 94 // step)
        if lines is not None:
            break
    else:
        lines = _wrap(pen, text, font, WIDTH - 110, 99)[:94 // step]
    top = 4 + (94 - len(lines) * step) // 2
    for i, line in enumerate(lines):
        pen.text((104, top + i * step), line, font=font, fill=0)
    pen.rectangle((0, 102, WIDTH, HEIGHT), fill=0)
    where = f"claudebot.local   {address}" if address else "No Wi-Fi yet"
    pen.text((8, 105), where, font=_font(12), fill=255)
    return image


def _face(pen, face, x, y, size):
    """Simple shapes, thick enough to read across a room."""
    s = size / 84
    pen.rounded_rectangle((x, y, x + size, y + size), radius=int(18 * s), outline=0, width=4)
    left, right, eyes = x + 26 * s, x + 58 * s, y + 34 * s

    def dot(cx, cy, r, fill=0, width=0):
        pen.ellipse((cx - r, cy - r, cx + r, cy + r), fill=fill, outline=0, width=width or 1)

    def mouth(box, start, end):
        pen.arc(tuple(v * s + o for v, o in zip(box, (x, y, x, y))), start, end, fill=0, width=5)

    if face == "sleepy":
        for cx in (left, right):
            pen.arc((cx - 9, eyes - 6, cx + 9, eyes + 8), 10, 170, fill=0, width=4)
        pen.line((x + 34 * s, y + 62 * s, x + 50 * s, y + 62 * s), fill=0, width=4)
    elif face == "thinking":
        for cx in (left, right):
            dot(cx + 4, eyes - 6, 7)
        pen.line((x + 30 * s, y + 63 * s, x + 54 * s, y + 58 * s), fill=0, width=5)
    elif face == "curious":
        dot(left, eyes, 6)
        dot(right, eyes - 2, 11, 255, 4)
        dot(right, eyes - 2, 4)
        mouth((30, 50, 54, 68), 10, 170)
    elif face == "surprised":
        for cx in (left, right):
            dot(cx, eyes, 10, 255, 4)
            dot(cx, eyes, 3)
        dot(x + 42 * s, y + 62 * s, 8, 255, 4)
    elif face == "sad":
        for cx in (left, right):
            dot(cx, eyes, 7)
        mouth((26, 56, 58, 80), 200, 340)
    else:
        for cx in (left, right):
            dot(cx, eyes, 8)
        mouth((22, 36, 62, 70), 15, 165)
