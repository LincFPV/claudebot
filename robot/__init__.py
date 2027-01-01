"""ClaudeBot: lets Claude see through a camera and drive a Raspberry Pi Build HAT."""

import os

from .client import Robot, RobotError

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "VERSION"),
          encoding="utf-8") as _f:
    __version__ = _f.read().strip()

__all__ = ["Robot", "RobotError"]
