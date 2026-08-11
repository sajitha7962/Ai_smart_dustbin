"""
config.py – Central configuration for AI Smart Dustbin.
Change BIN_HEIGHT and SERIAL_PORT here; do NOT hard-code them elsewhere.
"""
import os

# ---------------------------------------------------------------------------
# Hardware / Serial
# ---------------------------------------------------------------------------
# Override with environment variable:  set ARDUINO_PORT=COM4  (Windows)
SERIAL_PORT = os.getenv("ARDUINO_PORT", "COM7")   # Arduino UNO detected on COM7
BAUD_RATE   = 9600
SERIAL_TIMEOUT = 2          # seconds to wait for a byte before timeout

# ---------------------------------------------------------------------------
# Physical Dustbin
# ---------------------------------------------------------------------------
# Distance (in cm) from the ultrasonic sensor to the BOTTOM of the empty bin.
# Change this ONE value to match your actual bin depth.
BIN_HEIGHT = 30.0           # centimetres

# ---------------------------------------------------------------------------
# Status thresholds  (fill percentage %)
# ---------------------------------------------------------------------------
THRESHOLD_NORMAL      = 0
THRESHOLD_MEDIUM      = 50
THRESHOLD_ALMOST_FULL = 75
THRESHOLD_FULL        = 90

# ---------------------------------------------------------------------------
# Dashboard / real-time polling
# ---------------------------------------------------------------------------
GRAPH_HISTORY_LIMIT = 200   # maximum number of points kept on the live graph
DISCONNECT_TIMEOUT  = 10    # seconds without a reading → mark as Disconnected

# ---------------------------------------------------------------------------
# Machine-Learning
# ---------------------------------------------------------------------------
ML_MIN_READINGS       = 10   # need at least this many DB rows before training
ML_WASTE_RESET_DROP   = 20.0 # if fill drops by this many %, assume bin emptied
ML_TARGET_FILL        = 90.0 # percentage we are predicting time-to-reach

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
DATABASE_PATH = os.path.join(os.path.dirname(__file__), "smart_dustbin.db")
