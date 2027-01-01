"""A pretend e-paper controller that keeps what it is sent and shows it when told to refresh."""

import time


class FakePanel:
    def __init__(self):
        self.shown, self.when, self.asleep, self.broken = [], [], False, False
        self._memory, self._last, self.window = b"", None, None

    def reset(self):
        self.asleep = False

    def wait(self):
        if self.broken:
            from robot.screen import ScreenError
            raise ScreenError("The screen isn't answering. Check its wires")

    def command(self, code, *data):
        assert not self.asleep, "a sleeping panel ignores commands"
        self._last = code
        if code == 0x44:
            self.window = data
        if code == 0x20:
            from PIL import Image
            assert len(self._memory) == 16 * 250, len(self._memory)
            self.shown.append(Image.frombytes("1", (122, 250), self._memory).rotate(-90, expand=True))
            self.when.append(time.monotonic())
        if code == 0x10:
            self.asleep = True

    def data(self, block):
        assert self._last == 0x24
        self._memory = bytes(block)
