"""Optional serial RFID reader. Firmware still owns the reader; this only parses lines."""

from __future__ import annotations

import logging
import threading
import uuid

logger = logging.getLogger(__name__)


def parse_rfid_line(line: str) -> str | None:
    text = line.strip()
    if not text:
        return None
    prefix = "RFID:"
    if not text.upper().startswith(prefix):
        return None
    uid = text[len(prefix) :].strip()
    return uid or None


class SerialRfidReader:
    def __init__(self, port: str, baud: int, device_id: str, on_scan, reconnect_seconds: float = 2.0) -> None:
        self.port = port
        self.baud = baud
        self.device_id = device_id
        self.on_scan = on_scan
        self.reconnect_seconds = reconnect_seconds
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="rfid-serial", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=3)

    def _run(self) -> None:
        import serial

        while not self._stop.is_set():
            try:
                with serial.Serial(self.port, self.baud, timeout=1) as handle:
                    logger.info("Serial RFID connected on %s", self.port)
                    while not self._stop.is_set():
                        raw = handle.readline()
                        if not raw:
                            continue
                        uid = parse_rfid_line(raw.decode("utf-8", errors="replace"))
                        if uid is None:
                            logger.info("Ignored serial frame")
                            continue
                        self.on_scan(self.device_id, uuid.uuid4().hex, uid)
            except Exception:
                logger.warning("Serial RFID disconnected; retrying")
                self._stop.wait(self.reconnect_seconds)


def run_read_loop(port_factory, handler, stop_event: threading.Event, reconnect_seconds: float = 0.01) -> None:
    """Testable loop. port_factory returns a context manager with readline()."""
    while not stop_event.is_set():
        try:
            with port_factory() as handle:
                while not stop_event.is_set():
                    raw = handle.readline()
                    if not raw:
                        stop_event.set()
                        break
                    if isinstance(raw, bytes):
                        text = raw.decode("utf-8", errors="replace")
                    else:
                        text = str(raw)
                    uid = parse_rfid_line(text)
                    if uid is None:
                        continue
                    handler(uid)
        except Exception:
            logger.warning("Serial RFID disconnected; retrying")
            if stop_event.wait(reconnect_seconds):
                break
