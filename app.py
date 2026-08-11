"""
app.py – Flask application for AI Smart Dustbin.

Start with:
    python app.py

Then open:  http://localhost:5000

Environment variables:
    ARDUINO_PORT   – COM port of the Arduino (default: COM3)
    PORT           – HTTP port (default: 5000)
"""
import logging
import os
from flask import Flask, jsonify, render_template

import database
import serial_reader
import prediction
from config import GRAPH_HISTORY_LIMIT, DISCONNECT_TIMEOUT

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s – %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Flask app
# ---------------------------------------------------------------------------
app = Flask(__name__)


# ---------------------------------------------------------------------------
# API Endpoints
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    """Serve the dashboard HTML."""
    return render_template("index.html")


@app.route("/api/latest")
def api_latest():
    """
    Return the most recent sensor reading from the serial reader's live state.
    Falls back to the latest database row if the Arduino is currently disconnected.

    Response fields:
        distance_cm, fill_percentage, status, timestamp, connected
    """
    live = serial_reader.get_state()

    if live["fill_percentage"] is not None:
        return jsonify({
            "distance_cm":     live["distance_cm"],
            "fill_percentage": live["fill_percentage"],
            "status":          live["status"],
            "timestamp":       live["timestamp"],
            "connected":       live["connected"],
            "source":          "live",
        })

    # Fallback: last stored row
    row = database.get_latest_reading()
    if row:
        return jsonify({
            "distance_cm":     row["distance_cm"],
            "fill_percentage": row["fill_percentage"],
            "status":          _fill_to_status(row["fill_percentage"]),
            "timestamp":       row["timestamp"],
            "connected":       False,
            "source":          "database",
        })

    return jsonify({
        "distance_cm":     None,
        "fill_percentage": None,
        "status":          "UNKNOWN",
        "timestamp":       None,
        "connected":       False,
        "source":          "none",
    })


@app.route("/api/history")
def api_history():
    """
    Return recent historical readings for the live graph.
    Limited to GRAPH_HISTORY_LIMIT most recent entries.
    """
    rows = database.get_history(limit=GRAPH_HISTORY_LIMIT)
    return jsonify(rows)


@app.route("/api/status")
def api_status():
    """Return Arduino connection status and basic stats."""
    live = serial_reader.get_state()
    return jsonify({
        "connected":      live["connected"],
        "last_updated":   live["timestamp"],
        "error":          live["error"],
        "total_readings": database.count_readings(),
    })


@app.route("/api/prediction")
def api_prediction():
    """
    Return ML prediction and filling rate.

    NOTE:
    - The 90% threshold detection is RULE-BASED (not AI).
    - This endpoint provides MACHINE LEARNING predictions about *when*
      the dustbin will reach 90% based on historical filling patterns.
    """
    try:
        pred  = prediction.get_prediction()
        frate = prediction.get_filling_rate()
        return jsonify({
            "prediction":   pred,
            "filling_rate": frate,
        })
    except Exception as exc:
        logger.error("Prediction endpoint error: %s", exc)
        return jsonify({
            "prediction": {
                "status":  "unavailable",
                "message": "Prediction service error.",
            },
            "filling_rate": {
                "rate_per_hour": None,
                "message": "Collecting data…",
            },
        })


# ---------------------------------------------------------------------------
# Helper (duplicated from serial_reader to keep endpoints self-contained)
# ---------------------------------------------------------------------------
def _fill_to_status(fill: float) -> str:
    from config import (THRESHOLD_FULL, THRESHOLD_ALMOST_FULL,
                        THRESHOLD_MEDIUM)
    if fill >= THRESHOLD_FULL:
        return "DUSTBIN FULL"
    if fill >= THRESHOLD_ALMOST_FULL:
        return "ALMOST FULL"
    if fill >= THRESHOLD_MEDIUM:
        return "MEDIUM"
    return "NORMAL"


# ---------------------------------------------------------------------------
# Startup
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    logger.info("=== AI Smart Dustbin – Starting ===")

    # 1. Initialise database
    database.init_db()
    logger.info("Database ready.")

    # 2. Start Arduino serial reader in background thread
    serial_reader.start_reader_thread()
    logger.info("Serial reader thread started.")

    # 3. Start Flask development server
    port = int(os.getenv("PORT", 5000))
    logger.info("Dashboard available at http://localhost:%d", port)
    app.run(host="0.0.0.0", port=port, debug=False, use_reloader=False)
