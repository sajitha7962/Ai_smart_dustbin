/*
  smart_dustbin_tinkercad.ino
  ============================
  ██████████████████████████████████████████████████████
  ██  [SIMULATION] – FOR TINKERCAD USE ONLY           ██
  ██  DO NOT CONNECT THIS TO THE PYTHON BACKEND.      ██
  ██  This sketch prefixes "[SIMULATION]" to output   ██
  ██  so it cannot be parsed by serial_reader.py.     ██
  ██████████████████████████████████████████████████████

  Purpose:
    Simulate the HC-SR04 distance measurement logic independently
    in Tinkercad so you can verify the sensor math before using
    real hardware.

  Simulation behaviour:
    The virtual distance cycles from BIN_HEIGHT down to 0 and back,
    mimicking a bin filling and being emptied. This is FAKE data
    and is clearly labelled in the output.

  Output (Serial Monitor, 9600 baud):
    [SIMULATION] DISTANCE:25.42,FILL:15.27
    [SIMULATION] DISTANCE:24.10,FILL:19.67

  The "[SIMULATION]" prefix intentionally prevents this output from
  being parsed by the real Python backend (serial_reader.py expects
  the format "DISTANCE:x,FILL:y" without any prefix).
*/

// ---------------------------------------------------------------------------
// Configuration (match the real sketch)
// ---------------------------------------------------------------------------
const float BIN_HEIGHT = 30.0;   // centimetres (same as smart_dustbin.ino)

// ---------------------------------------------------------------------------
// Pins (same as real hardware)
// ---------------------------------------------------------------------------
const int TRIG_PIN = 9;
const int ECHO_PIN = 10;

// ---------------------------------------------------------------------------
// Simulation state
// ---------------------------------------------------------------------------
float simDistance        = BIN_HEIGHT;  // start empty
float simStep            = -0.5;        // cm per second; negative = filling
const unsigned long SEND_INTERVAL_MS = 1000;
unsigned long lastSendTime = 0;


void setup() {
  Serial.begin(9600);
  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);

  Serial.println(F("========================================"));
  Serial.println(F("  AI Smart Dustbin – TINKERCAD SIM"));
  Serial.println(F("  This is SIMULATED data only."));
  Serial.println(F("========================================"));
}


// ---------------------------------------------------------------------------
// Real HC-SR04 measurement (also compiled in Tinkercad for wiring validation)
// ---------------------------------------------------------------------------
float measureRealDistanceCm() {
  digitalWrite(TRIG_PIN, LOW);
  delayMicroseconds(2);
  digitalWrite(TRIG_PIN, HIGH);
  delayMicroseconds(10);
  digitalWrite(TRIG_PIN, LOW);

  unsigned long duration = pulseIn(ECHO_PIN, HIGH, 30000UL);
  if (duration == 0) return -1.0;
  return (float)duration * 0.0343 / 2.0;
}


void loop() {
  unsigned long now = millis();

  if (now - lastSendTime >= SEND_INTERVAL_MS) {
    lastSendTime = now;

    // --- Option 1: Use virtual sensor (uncomment to use real HC-SR04 in sim) ---
    // float distance = measureRealDistanceCm();
    // if (distance < 0) return;  // sensor timeout

    // --- Option 2: Use simulated ramp (default for Tinkercad) -----------------
    simDistance += simStep;

    // Bounce at limits (simulate emptying when full, filling when empty)
    if (simDistance <= 0.0) {
      simDistance = 0.0;
      simStep = 0.5;            // reverse: bin emptying
    }
    if (simDistance >= BIN_HEIGHT) {
      simDistance = BIN_HEIGHT;
      simStep = -0.5;           // reverse: bin filling
    }

    float distance   = simDistance;
    float fillPercent = ((BIN_HEIGHT - distance) / BIN_HEIGHT) * 100.0;

    // Clamp
    if (fillPercent < 0.0)   fillPercent = 0.0;
    if (fillPercent > 100.0) fillPercent = 100.0;

    // -----------------------------------------------------------------------
    // IMPORTANT: "[SIMULATION]" prefix makes this unparseable by serial_reader.py
    // -----------------------------------------------------------------------
    Serial.print(F("[SIMULATION] DISTANCE:"));
    Serial.print(distance, 2);
    Serial.print(F(",FILL:"));
    Serial.println(fillPercent, 2);
  }
}
