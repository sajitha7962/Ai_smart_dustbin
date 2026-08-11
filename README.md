# AI Smart Dustbin – Real-Time Waste-Level Monitoring & AI-Based Fullness Prediction

A complete local IoT + AI application that reads real distance measurements from a
**HC-SR04 ultrasonic sensor** connected to an **Arduino UNO** via USB, stores the data
in SQLite, and displays a live engineering dashboard with Machine Learning predictions.

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Problem Statement](#2-problem-statement)
3. [Solution](#3-solution)
4. [Hardware](#4-hardware)
5. [Wiring](#5-wiring)
6. [Arduino Setup](#6-arduino-setup)
7. [Python Setup](#7-python-setup)
8. [COM Port Configuration](#8-com-port-configuration)
9. [Installing Dependencies](#9-installing-dependencies)
10. [Database](#10-database)
11. [Running the Backend](#11-running-the-backend)
12. [Opening the Dashboard](#12-opening-the-dashboard)
13. [How Real-Time Data Works](#13-how-real-time-data-works)
14. [How Fill Percentage is Calculated](#14-how-fill-percentage-is-calculated)
15. [How 90% Detection Works](#15-how-90-detection-works)
16. [How AI Prediction Works](#16-how-ai-prediction-works)
17. [Collecting Sufficient Training Data](#17-collecting-sufficient-training-data)
18. [Troubleshooting](#18-troubleshooting)
19. [Project Architecture](#19-project-architecture)
20. [Tinkercad Simulation](#20-tinkercad-simulation)

---

## 1. Project Overview

| Item | Details |
|---|---|
| Hardware | Arduino UNO + HC-SR04 |
| Backend | Python 3.10+, Flask, PySerial |
| Database | SQLite (`smart_dustbin.db`) |
| AI / ML | scikit-learn Linear Regression |
| Frontend | HTML + CSS + JavaScript + Chart.js |
| Connectivity | USB Serial (no Wi-Fi, no cloud) |

---

## 2. Problem Statement

Dustbins are often collected on a fixed schedule regardless of actual fill level,
leading to:
- Overflowing bins before collection
- Unnecessary collection trips when bins are almost empty
- Inefficient waste management

---

## 3. Solution

An ultrasonic sensor mounted at the top of the bin measures the empty space between
the sensor and the waste surface. A Python backend reads this data in real time,
stores it in SQLite, and uses Machine Learning to predict when the bin will reach 90%
capacity — enabling proactive collection before overflow.

---

## 4. Hardware

You need only:

- **Arduino UNO**
- **HC-SR04 Ultrasonic Sensor**
- **USB-A to USB-B cable** (Arduino cable)
- **Physical dustbin or container**
- **Laptop/Desktop** running Python 3.10+

No ESP32, Raspberry Pi, Firebase, MQTT, or cloud services are required.

---

## 5. Wiring

```
HC-SR04 Pin → Arduino UNO Pin
─────────────────────────────
VCC         → 5V
GND         → GND
TRIG        → D9
ECHO        → D10
```

Mount the HC-SR04 at the **top inside** the bin, facing downward.
The sensor measures the distance to the waste surface (empty space).

---

## 6. Arduino Setup

1. Open **Arduino IDE** (1.8.x or 2.x).
2. Open `smart_dustbin.ino`.
3. **Set your bin height** at the top of the sketch if different from 30 cm:
   ```cpp
   const float BIN_HEIGHT = 30.0;  // change to your bin depth in cm
   ```
4. Select **Board → Arduino UNO**.
5. Select the correct **Port** (e.g., `COM3` on Windows).
6. Click **Upload**.
7. Open **Serial Monitor** (9600 baud) to verify output:
   ```
   DISTANCE:25.42,FILL:15.27
   DISTANCE:24.10,FILL:19.67
   ```
8. **Close** the Serial Monitor before running `app.py` — only one application
   can hold the serial port at a time.

---

## 7. Python Setup

Requirements: **Python 3.10 or newer**

Check your version:
```bash
python --version
```

---

## 8. COM Port Configuration

The Arduino COM port is configured in **one place only**: `config.py`.

```python
# config.py
SERIAL_PORT = os.getenv("ARDUINO_PORT", "COM3")
```

### Option A – Edit `config.py`
Change `"COM3"` to your actual port (e.g., `"COM4"`, `"COM5"`).

### Option B – Environment variable (Windows PowerShell)
```powershell
$env:ARDUINO_PORT = "COM4"
python app.py
```

### Finding your COM port
- Open **Device Manager → Ports (COM & LPT)**
- Look for **USB-SERIAL CH340** or **Arduino UNO (COMx)**

---

## 9. Installing Dependencies

```bash
cd smart_dustbin
pip install -r requirements.txt
```

Packages installed:
| Package | Purpose |
|---|---|
| Flask | Web server & REST API |
| pyserial | Arduino USB serial communication |
| pandas | Data manipulation for ML |
| numpy | Numerical operations |
| scikit-learn | Linear Regression ML model |

---

## 10. Database

SQLite database is created **automatically** on first run.

- **File:** `smart_dustbin.db` (in the project folder)
- **Table:** `sensor_readings`

| Column | Type | Description |
|---|---|---|
| id | INTEGER | Auto-increment primary key |
| timestamp | TEXT | ISO-format timestamp (backend-generated) |
| distance_cm | REAL | Raw sensor measurement in centimetres |
| fill_percentage | REAL | Calculated fill level (0–100%) |

No manual setup required. The database initialises when you run `app.py`.

---

## 11. Running the Backend

```bash
cd smart_dustbin
python app.py
```

Expected console output:
```
15:30:20 [INFO] root – === AI Smart Dustbin – Starting ===
15:30:20 [INFO] database – Database initialised at smart_dustbin.db
15:30:20 [INFO] root – Serial reader thread started.
15:30:20 [INFO] serial_reader – Connecting to Arduino on COM3 at 9600 baud…
15:30:22 [INFO] serial_reader – Serial port COM3 opened successfully.
15:30:22 [INFO] root – Dashboard available at http://localhost:5000
```

If the Arduino is not connected, the app still starts. It retries the serial
connection every 5 seconds in the background.

---

## 12. Opening the Dashboard

After `python app.py` is running:

Open your browser and go to:
```
http://localhost:5000
```

The dashboard updates automatically every **1 second** without any page refresh.

---

## 13. How Real-Time Data Works

```
Arduino (HC-SR04) → USB Serial
  ↓
Python serial_reader.py  (background thread, reads every ~1 s)
  ↓
Parsed & validated → stored in SQLite
  ↓
Flask REST API  (/api/latest, /api/history, /api/prediction)
  ↓
JavaScript fetch()  (polls /api/latest every 1 s)
  ↓
Dashboard updates: fill %, distance, status, graph, AI prediction
```

---

## 14. How Fill Percentage is Calculated

The HC-SR04 is mounted at the **top** of the bin and measures the **empty space**
(distance to the waste surface).

```
fill_percentage = ((BIN_HEIGHT - distance_cm) / BIN_HEIGHT) × 100
```

| Scenario | distance_cm | fill_percentage |
|---|---|---|
| Empty bin | 30 cm (= BIN_HEIGHT) | 0% |
| Half full | 15 cm | 50% |
| Almost full | 3 cm | 90% |
| Full | 0 cm | 100% |

`BIN_HEIGHT` is set once in `config.py` (default: 30 cm).

---

## 15. How 90% Detection Works

**This is RULE-BASED — not AI.**

The backend applies a fixed threshold:

```python
if fill_percentage >= 90:
    status = "DUSTBIN FULL"
```

When the dashboard receives a fill ≥ 90%:
- Status card turns red: `DUSTBIN FULL`
- Red alert banner appears at the top
- Dustbin visualisation shows a red, overflowing state
- Bin lid animates open
- Pulsing red indicator activates

When fill drops below 90% (bin emptied), all states revert automatically.

---

## 16. How AI Prediction Works

**The Machine Learning component predicts *when* the bin will reach 90%.**

### Model
- **Algorithm:** Linear Regression (`sklearn.linear_model.LinearRegression`)
- **Feature (X):** Elapsed seconds since the start of the current filling cycle
- **Target (y):** Fill percentage

### Training
1. All readings since the last bin-emptying event are loaded from SQLite.
2. A "bin-emptying event" is detected when fill drops by > 20% in one step.
3. The model fits a linear trend to the fill-vs-time data.
4. It extrapolates to find when fill = 90%.

### Prediction output
```
Machine learning predicts 90% capacity in approximately 3.5 hours (ETA: 19:00).
```

### Internal evaluation (logged, not displayed as accuracy)
- **R² score** – how well the linear model fits the data
- **Mean Absolute Error (MAE)** – average prediction error in %

### Important distinction
> ❌ "AI detected the bin is 90% full." ← **WRONG**
>
> ✅ "Rule-based threshold detected that the bin has reached 90%." ← **CORRECT**
>
> ✅ "Machine learning predicts *when* the bin will reach 90% based on historical
> filling patterns." ← **CORRECT**

---

## 17. Collecting Sufficient Training Data

The ML model requires a **minimum of 10 readings** within a single filling cycle
before it generates predictions.

At 1 reading/second, you will have enough data in **10 seconds**.
However, the prediction quality improves significantly over time (minutes to hours).

**To get good predictions:**
1. Let the bin fill gradually while `app.py` is running.
2. Do not empty and refill rapidly — the model needs a consistent trend.
3. The dashboard shows a progress bar: `X / 10 readings collected`.

If the bin is emptied, the model automatically detects the reset and starts
learning the new filling cycle.

---

## 18. Troubleshooting

### "Cannot open COM3"
- Check Device Manager for the actual COM port.
- Set the correct port: `ARDUINO_PORT=COM4 python app.py`
- Close Arduino IDE Serial Monitor — it blocks the port.

### Dashboard shows "--" for all values
- Arduino is not sending data yet. Check that `smart_dustbin.ino` is uploaded.
- Verify wiring: TRIG → D9, ECHO → D10.
- Open Arduino Serial Monitor (close it before running app.py) and confirm output.

### "DISTANCE:0.00,FILL:100.00" immediately
- The HC-SR04 is detecting something very close. Check if the sensor face is clear.

### Prediction shows "No clear increasing fill trend"
- The bin may be empty or nearly full already.
- Put some material in the bin and let it accumulate gradually.

### Port access denied on Windows
- Another application (Arduino IDE, another terminal) has the port open.
- Restart Arduino IDE and close all Serial Monitor windows.

### `ModuleNotFoundError`
```bash
pip install -r requirements.txt
```

### Graph not loading
- Check browser console (F12) for errors.
- Verify Flask is running on port 5000.

---

## 19. Project Architecture

```
smart_dustbin/
│
├── app.py            # Flask app: API endpoints, startup
├── config.py         # ← ALL configuration here (BIN_HEIGHT, COM port, etc.)
├── database.py       # SQLite init, insert, query
├── serial_reader.py  # PySerial background thread, parser, shared state
├── prediction.py     # scikit-learn LinearRegression, filling rate calculation
├── requirements.txt
├── README.md
├── smart_dustbin.ino # Arduino sketch (HC-SR04 + serial output)
│
├── smart_dustbin.db  # Auto-created SQLite database
│
├── templates/
│   └── index.html    # Dashboard HTML (Jinja2 template)
│
└── static/
    ├── css/
    │   └── style.css     # Dark IoT dashboard styles
    └── js/
        └── dashboard.js  # Real-time polling, Chart.js, UI updates
```

### Data flow

```
[HC-SR04]
    │ acoustic pulse
    ↓
[Arduino UNO]   smart_dustbin.ino
    │ "DISTANCE:25.42,FILL:15.27\n"  @ 9600 baud
    ↓ USB
[serial_reader.py]  background thread
    │ parse, validate
    ├→ [SQLite: sensor_readings]
    └→ shared state dict
           │
[Flask API]   app.py
    ├── GET /api/latest     → live state
    ├── GET /api/history    → SQLite history
    ├── GET /api/status     → connection info
    └── GET /api/prediction → ML prediction + fill rate
           │
[dashboard.js]  browser
    ├── fetch /api/latest every 1 s
    ├── fetch /api/prediction every 10 s
    └── updates: % label, distance, status, bin visual, chart, AI card
```

---

## 20. Tinkercad Simulation

A Tinkercad-compatible version of the sensor logic is provided for simulation
**only**. It generates simulated distance readings and is clearly marked as
`[SIMULATION]` in its Serial output:

```
[SIMULATION] DISTANCE:25.42,FILL:15.27
```

The `[SIMULATION]` prefix intentionally **does not match** the Python parser's
expected format (`DISTANCE:x,FILL:y` without prefix), so simulated data will
**never** enter the real database.

To use the simulation for testing the sensor logic independently:
1. Upload `smart_dustbin_tinkercad.ino` to the Tinkercad simulator.
2. Open the Serial Monitor inside Tinkercad.
3. Do **NOT** connect this to the Python backend — it is for visual validation only.

See `smart_dustbin_tinkercad.ino` for the full simulation sketch.
