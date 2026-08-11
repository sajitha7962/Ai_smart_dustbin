"""
serial_reader.py – Background thread that reads Arduino serial data.

Supported Arduino output format (your sketch):
    Fill Level: 72.40% → ALMOST FULL
    Fill Level: 15.27% → NORMAL

Distance is reverse-calculated from fill% using BIN_HEIGHT:
    distance_cm = BIN_HEIGHT * (1 - fill / 100)

The thread writes parsed values into the shared `state` dict and
persists them to SQLite via database.insert_reading().

If the Arduino is disconnected or sends invalid data the thread logs
the error and keeps running so the Flask server never crashes.
"""
import threading
import logging
import time
from datetime import datetime

import serial
import serial.tools.list_ports

import database
from config import (
    SERIAL_PORT, BAUD_RATE, SERIAL_TIMEOUT,
    BIN_HEIGHT, DISCONNECT_TIMEOUT
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Shared state – read by Flask API handlers (thread-safe via GIL for simple
# dict writes; no complex transaction needed here).
# ---------------------------------------------------------------------------
state = {
    "distance_cm":      None,
    "fill_percentage":  None,
    "status":           "NORMAL",
    "timestamp":        None,
    "connected":        False,
    "last_valid_time":  None,   # datetime of last successful parse
    "error":            None,
}

_state_lock = threading.Lock()


def _get_status(fill: float) -> str:
    """Map fill percentage to a human-readable status label."""
    from config import (
        THRESHOLD_MEDIUM, THRESHOLD_ALMOST_FULL, THRESHOLD_FULL
    )
    if fill >= THRESHOLD_FULL:
        return "DUSTBIN FULL"
    if fill >= THRESHOLD_ALMOST_FULL:
        return "ALMOST FULL"
    if fill >= THRESHOLD_MEDIUM:
        return "MEDIUM"
    return "NORMAL"


def _parse_line(line: str) -> tuple[float, float] | None:
    """
    Parse one Arduino output line.

    Supports the user's sketch format:
        'Fill Level: 72.40% → ALMOST FULL'
        'Fill Level: 15.27% → NORMAL'

    Distance is reverse-calculated:
        distance_cm = BIN_HEIGHT * (1 - fill / 100)

    Returns: (distance_cm, fill_percentage) or None on parse error.
    """
    try:
        line = line.strip()
        if not line:
            return None

        # ── Format: "Fill Level: 72.40% → ALMOST FULL" ──────────────────
        if line.startswith("Fill Level:"):
            # Extract the number between ': ' and '%'
            after_colon = line.split(":", 1)[1].strip()   # '72.40% → ALMOST FULL'
            pct_str     = after_colon.split("%")[0].strip()  # '72.40'
            fill        = float(pct_str)

            # Validate fill range
            if not (0.0 <= fill <= 100.0):
                logger.warning("Fill percentage out of range: %.2f%%", fill)
                return None

            # Reverse-calculate distance from fill percentage
            distance = BIN_HEIGHT * (1.0 - fill / 100.0)
            distance = max(0.0, min(BIN_HEIGHT, distance))
            return distance, fill

        # ── Legacy format: "DISTANCE:25.42,FILL:15.27" (kept for compatibility)
        if "DISTANCE:" in line and "FILL:" in line:
            parts = line.split(",")
            if len(parts) != 2:
                return None
            dist_part = parts[0].strip()
            fill_part  = parts[1].strip()
            distance   = float(dist_part.split(":")[1])
            fill       = float(fill_part.split(":")[1])
            if not (0 <= distance <= BIN_HEIGHT * 1.2):
                logger.warning("Distance out of expected range: %.2f cm", distance)
                return None
            if not (0.0 <= fill <= 100.0):
                logger.warning("Fill percentage out of range: %.2f%%", fill)
                return None
            return distance, fill

        return None   # unrecognised line

    except (ValueError, IndexError) as exc:
        logger.debug("Parse error on line %r: %s", line, exc)
        return None


def _reader_loop() -> None:
    """Infinite loop: open serial port, read lines, handle disconnects."""
    ser = None

    while True:
        # ---- Attempt to open the serial port --------------------------------
        try:
            logger.info("Connecting to Arduino on %s at %d baud …",
                        SERIAL_PORT, BAUD_RATE)
            ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=SERIAL_TIMEOUT)
            time.sleep(2)   # let Arduino reset after DTR toggle
            ser.reset_input_buffer()
            logger.info("Serial port %s opened successfully.", SERIAL_PORT)

            with _state_lock:
                state["connected"] = True
                state["error"] = None

        except serial.SerialException as exc:
            with _state_lock:
                state["connected"] = False
                state["error"] = str(exc)
            logger.error("Cannot open %s: %s. Retrying in 5 s …",
                         SERIAL_PORT, exc)
            time.sleep(5)
            continue

        # ---- Read loop -------------------------------------------------------
        try:
            while True:
                raw = ser.readline()          # blocks until \n or timeout
                if not raw:
                    # Timeout with no data → check disconnect timeout
                    _check_disconnect_timeout()
                    continue

                line = raw.decode("utf-8", errors="replace")
                parsed = _parse_line(line)

                if parsed is None:
                    logger.debug("Ignored line: %r", line.strip())
                    continue

                distance_cm, fill_pct = parsed
                now = datetime.now()

                # Persist to SQLite
                database.insert_reading(distance_cm, fill_pct)

                # Update shared state
                with _state_lock:
                    state["distance_cm"]     = round(distance_cm, 2)
                    state["fill_percentage"] = round(fill_pct, 2)
                    state["status"]          = _get_status(fill_pct)
                    state["timestamp"]       = now.strftime("%Y-%m-%d %H:%M:%S")
                    state["last_valid_time"] = now
                    state["connected"]       = True
                    state["error"]           = None

                logger.debug("Reading: %.2f cm | %.2f%%", distance_cm, fill_pct)

        except serial.SerialException as exc:
            logger.warning("Serial read error: %s. Reconnecting …", exc)
            with _state_lock:
                state["connected"] = False
                state["error"] = str(exc)
            if ser:
                try:
                    ser.close()
                except Exception:
                    pass
            time.sleep(3)   # brief pause before retry

        except Exception as exc:
            logger.error("Unexpected error in reader loop: %s", exc)
            with _state_lock:
                state["connected"] = False
            if ser:
                try:
                    ser.close()
                except Exception:
                    pass
            time.sleep(3)


def _check_disconnect_timeout() -> None:
    """Mark as disconnected if no valid reading within DISCONNECT_TIMEOUT."""
    with _state_lock:
        last = state.get("last_valid_time")
        if last is not None:
            elapsed = (datetime.now() - last).total_seconds()
            if elapsed > DISCONNECT_TIMEOUT:
                state["connected"] = False


def start_reader_thread() -> threading.Thread:
    """Start the serial reader as a background daemon thread."""
    t = threading.Thread(target=_reader_loop, name="SerialReaderThread",
                         daemon=True)
    t.start()
    logger.info("Serial reader thread started.")
    return t


def get_state() -> dict:
    """Return a snapshot of the shared state (thread-safe copy)."""
    with _state_lock:
        return dict(state)
