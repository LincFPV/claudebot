"""Text messages over a Meshtastic radio plugged into USB.

Anyone in range can send the robot messages, so only one person can command it: the owner set in
Settings, and only by a direct message that the radio decrypted with that person's own key.
Everything else is just something Claude can read.
"""

import logging
import threading
import time
from collections import deque

log = logging.getLogger("claudebot.mesh")

# USB makers of common Meshtastic boards: Raspberry Pi, Espressif, Nordic-style, CP210x, CH34x.
USB_MAKERS = (0x2E8A, 0x303A, 0x239A, 0x10C4, 0x1A86)
PART_BYTES = 200        # a packet holds 233, and the radio needs some of that
MAX_PARTS = 3
PART_GAP = 4            # seconds, so long replies don't hog the shared channel
PER_HOUR = 40


class MeshError(Exception):
    """The message couldn't be sent."""


def split(text):
    """Cut text into radio-sized parts without breaking a character."""
    parts, text = [], " ".join(str(text).split())
    while text and len(parts) < MAX_PARTS:
        cut = text.encode()[:PART_BYTES].decode("utf-8", "ignore")
        if len(cut) < len(text) and " " in cut[-40:]:
            cut = cut[:cut.rindex(" ")]
        parts.append(cut)
        text = text[len(cut):].lstrip()
    if text:
        parts[-1] = parts[-1].encode()[:PART_BYTES - 3].decode("utf-8", "ignore") + "…"
    return parts


class Mesh:
    """Keeps the radio connected, stores what it hears, and sends replies."""

    def __init__(self, owner, connect=None):
        self.owner = owner
        self._connect = connect or self._open_radio
        self._link = None
        self._lost = threading.Event()
        self._heard = deque(maxlen=50)
        self._orders = deque(maxlen=5)
        self._sent = deque()
        self._lock = threading.Lock()
        self.state = "looking for the radio"
        threading.Thread(target=self._keep_connected, daemon=True).start()

    # ---- connection ------------------------------------------------------------------------

    def _open_radio(self):
        from serial.tools import list_ports
        import meshtastic.serial_interface
        ports = [p.device for p in list_ports.comports() if p.vid in USB_MAKERS]
        if not ports:
            raise MeshError("not plugged in")
        return meshtastic.serial_interface.SerialInterface(devPath=ports[0], timeout=60)

    def _keep_connected(self):
        from pubsub import pub
        pub.subscribe(self._on_text, "meshtastic.receive.text")
        pub.subscribe(self._on_lost, "meshtastic.connection.lost")
        while True:
            self._lost.clear()
            try:
                link = self._connect()
                self._link, self.state = link, "connected"
                log.info("Meshtastic radio connected")
                self._lost.wait()
                self.state = "lost the connection"
                link.close()
            except (Exception, SystemExit) as exc:   # the library exits the program on some errors
                if self.state != str(exc):
                    log.info("Meshtastic: %s", exc)
                self.state = str(exc) or "not answering"
            self._link = None
            time.sleep(10)

    def _on_lost(self, interface=None):
        if interface is self._link:
            self._lost.set()

    # ---- receiving ---------------------------------------------------------------------------

    def _on_text(self, packet, interface=None):
        if interface is not self._link:
            return
        text = (packet.get("decoded") or {}).get("text", "").strip()
        sender = packet.get("fromId") or f"!{packet.get('from', 0):08x}"
        me = getattr(getattr(interface, "myInfo", None), "my_node_num", None)
        direct = me is not None and packet.get("to") == me
        if not text:
            return
        owner = bool(self.owner and direct and sender == self.owner and packet.get("pkiEncrypted"))
        with self._lock:
            self._heard.append({"from": sender, "name": self._name(sender), "text": text[:300],
                                "direct": direct, "from_owner": owner,
                                "time": time.strftime("%H:%M")})
            if owner:
                self._orders.append(text[:300])

    def _name(self, node):
        try:
            return self._link.nodes[node]["user"]["longName"]
        except (AttributeError, KeyError, TypeError):
            return None

    def heard(self):
        with self._lock:
            return list(self._heard)

    def next_order(self):
        """The owner's next message, or None."""
        with self._lock:
            return self._orders.popleft() if self._orders else None

    # ---- sending ----------------------------------------------------------------------------

    def send(self, text):
        """Message the owner. Nobody else, so the robot can't spam the public channel."""
        if not self.owner:
            raise MeshError("No Meshtastic owner is set. Add your node ID in Settings")
        link = self._link
        if link is None:
            raise MeshError(f"The Meshtastic radio isn't ready ({self.state})")
        parts = split(text)
        if not parts:
            raise MeshError("The message is empty")
        now = time.monotonic()
        with self._lock:
            while self._sent and now - self._sent[0] > 3600:
                self._sent.popleft()
            if len(self._sent) + len(parts) > PER_HOUR:
                raise MeshError("That's enough messages for this hour. The mesh is shared")
            self._sent.extend([now] * len(parts))
        for i, part in enumerate(parts):
            if i:
                time.sleep(PART_GAP)
            try:
                link.sendText(part, destinationId=self.owner, wantAck=True)
            except (Exception, SystemExit) as exc:
                raise MeshError(f"The radio couldn't send it: {exc}") from None
        return {"sent": len(parts)}
