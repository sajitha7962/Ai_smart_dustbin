"""
prediction.py – Machine Learning prediction for AI Smart Dustbin.

IMPORTANT DISTINCTION (as required by the project specification):
  - The 90% threshold detection is RULE-BASED, not AI.
  - This module performs PREDICTIVE ANALYSIS using Linear Regression:
    it estimates *when* the dustbin will reach 90% based on the
    historical filling pattern observed in SQLite.

Model: scikit-learn LinearRegression
  Input  feature: elapsed_seconds since start of current filling cycle
  Target         : fill_percentage

The model predicts the time (seconds) at which fill_percentage = 90%.
"""
import logging
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.metrics import r2_score, mean_absolute_error

import database
from config import (
    ML_MIN_READINGS, ML_WASTE_RESET_DROP, ML_TARGET_FILL
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _load_and_segment_data() -> pd.DataFrame | None:
    """
    Load all readings from SQLite, detect bin-emptying events, and
    return only the *current* filling cycle (since the last emptying).

    A bin-emptying event is detected when the fill percentage drops by
    more than ML_WASTE_RESET_DROP in a single step.
    """
    rows = database.get_all_readings()
    if len(rows) < ML_MIN_READINGS:
        return None

    df = pd.DataFrame(rows)
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df = df.sort_values("timestamp").reset_index(drop=True)

    # Detect emptying events (large downward jumps)
    df["fill_diff"] = df["fill_percentage"].diff()
    reset_indices = df.index[df["fill_diff"] < -ML_WASTE_RESET_DROP].tolist()

    # Take only the segment after the last reset
    if reset_indices:
        last_reset = reset_indices[-1]
        df = df.iloc[last_reset:].reset_index(drop=True)

    if len(df) < ML_MIN_READINGS:
        logger.info("Current filling cycle has only %d readings; "
                    "need %d to train.", len(df), ML_MIN_READINGS)
        return None

    return df


def _has_increasing_trend(df: pd.DataFrame) -> bool:
    """Return True if the fill percentage shows a net upward trend."""
    if len(df) < 2:
        return False
    first_half_mean = df["fill_percentage"].iloc[:len(df)//2].mean()
    second_half_mean = df["fill_percentage"].iloc[len(df)//2:].mean()
    return second_half_mean > first_half_mean


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def get_prediction() -> dict:
    """
    Train a Linear Regression model on the current filling cycle and
    predict when the fill will reach ML_TARGET_FILL (90%).

    Returns a dict with the following keys:
      status         : "ok" | "collecting" | "unavailable"
      message        : Human-readable explanation
      hours_remaining: float or None
      eta_time       : "HH:MM" string or None
      r2_score       : float or None   (internal model quality)
      mae            : float or None   (internal model quality)
      readings_used  : int
      min_readings   : int
    """
    result = {
        "status":          "collecting",
        "message":         "Collecting enough real sensor data…",
        "hours_remaining": None,
        "eta_time":        None,
        "r2_score":        None,
        "mae":             None,
        "readings_used":   0,
        "min_readings":    ML_MIN_READINGS,
    }

    # ---- 1. Load and segment data ------------------------------------------
    df = _load_and_segment_data()
    total_readings = database.count_readings()
    result["readings_used"] = total_readings

    if df is None:
        result["message"] = (
            f"Collecting enough real sensor data… "
            f"({total_readings}/{ML_MIN_READINGS} readings so far)"
        )
        return result

    # ---- 2. Require an increasing trend ------------------------------------
    if not _has_increasing_trend(df):
        result["status"]  = "unavailable"
        result["message"] = (
            "No clear increasing fill trend detected yet. "
            "The bin may have just been emptied or is not accumulating waste."
        )
        return result

    # ---- 3. Check if already at / above target ----------------------------
    current_fill = df["fill_percentage"].iloc[-1]
    if current_fill >= ML_TARGET_FILL:
        result["status"]  = "ok"
        result["message"] = (
            f"The dustbin has already reached {current_fill:.1f}% - "
            "please empty it now."
        )
        result["hours_remaining"] = 0.0
        result["eta_time"] = datetime.now().strftime("%H:%M")
        return result

    # ---- 4. Build features -------------------------------------------------
    # Feature: elapsed seconds from the first reading in this cycle
    t0 = df["timestamp"].iloc[0]
    df["elapsed_seconds"] = (df["timestamp"] - t0).dt.total_seconds()

    X = df[["elapsed_seconds"]].values
    y = df["fill_percentage"].values

    # ---- 5. Train Linear Regression ----------------------------------------
    try:
        model = LinearRegression()
        model.fit(X, y)
    except Exception as exc:
        logger.error("Model training failed: %s", exc)
        result["status"]  = "unavailable"
        result["message"] = "Model training failed. Prediction unavailable."
        return result

    slope     = model.coef_[0]      # % per second
    intercept = model.intercept_

    # ---- 6. Internal model evaluation (logged, not shown as accuracy) ------
    y_pred = model.predict(X)
    r2  = r2_score(y, y_pred)
    mae = mean_absolute_error(y, y_pred)
    result["r2_score"] = round(r2, 4)
    result["mae"]      = round(mae, 4)
    logger.info("ML model – R²=%.4f  MAE=%.4f  slope=%.6f %%/s",
                r2, mae, slope)

    # ---- 7. Predict elapsed_seconds at which fill = ML_TARGET_FILL --------
    # LinearRegression: fill = slope * elapsed + intercept
    # → elapsed_target = (target - intercept) / slope
    if slope <= 1e-9:   # guard against zero / near-zero slope
        result["status"]  = "unavailable"
        result["message"] = (
            "Fill level is not increasing fast enough to predict time to full."
        )
        return result

    elapsed_at_target = (ML_TARGET_FILL - intercept) / slope   # seconds
    last_elapsed      = df["elapsed_seconds"].iloc[-1]
    remaining_seconds = elapsed_at_target - last_elapsed

    if remaining_seconds <= 0:
        # Model says target is already past (likely due to noisy data)
        result["status"]  = "ok"
        result["message"] = (
            "Based on the current filling pattern, the bin is expected "
            "to reach 90% very soon."
        )
        result["hours_remaining"] = 0.0
        result["eta_time"] = datetime.now().strftime("%H:%M")
        return result

    hours_remaining = remaining_seconds / 3600.0
    eta_dt          = datetime.now() + timedelta(seconds=remaining_seconds)

    result["status"]          = "ok"
    result["hours_remaining"] = round(hours_remaining, 2)
    result["eta_time"]        = eta_dt.strftime("%H:%M")

    # Build a friendly message
    if hours_remaining < 1:
        mins = int(hours_remaining * 60)
        result["message"] = (
            f"Machine learning predicts 90% capacity in approximately "
            f"{mins} minute(s) (ETA: {result['eta_time']})."
        )
    else:
        result["message"] = (
            f"Machine learning predicts 90% capacity in approximately "
            f"{hours_remaining:.1f} hour(s) (ETA: {result['eta_time']})."
        )

    return result


def get_filling_rate() -> dict:
    """
    Calculate the current filling rate in % per hour from recent history.

    Uses the current filling cycle (after the last detected emptying).
    Handles the case where the bin is being emptied (negative trend).

    Returns:
        rate_per_hour : float or None
        message       : str
    """
    rows = database.get_all_readings()
    if len(rows) < 2:
        return {"rate_per_hour": None, "message": "Collecting data…"}

    df = pd.DataFrame(rows)
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df = df.sort_values("timestamp").reset_index(drop=True)

    # Detect emptying events and use only the current cycle
    df["fill_diff"] = df["fill_percentage"].diff()
    reset_indices = df.index[df["fill_diff"] < -ML_WASTE_RESET_DROP].tolist()
    if reset_indices:
        df = df.iloc[reset_indices[-1]:].reset_index(drop=True)

    if len(df) < 2:
        return {"rate_per_hour": None, "message": "Collecting data…"}

    # Simple linear fit over elapsed time → fill
    t0 = df["timestamp"].iloc[0]
    df["elapsed_hours"] = (df["timestamp"] - t0).dt.total_seconds() / 3600.0

    X = df[["elapsed_hours"]].values
    y = df["fill_percentage"].values

    # Guard: if all readings were at t=0 (same second), return collecting
    if df["elapsed_hours"].max() < 1e-6:
        return {"rate_per_hour": None, "message": "Collecting data..."}

    model = LinearRegression()
    model.fit(X, y)
    rate = model.coef_[0]   # % per hour

    if rate < 0:
        return {
            "rate_per_hour": None,
            "message": "Fill level is decreasing (bin may have been emptied recently)."
        }

    return {
        "rate_per_hour": round(rate, 2),
        "message": f"{rate:.1f} % / hour"
    }
