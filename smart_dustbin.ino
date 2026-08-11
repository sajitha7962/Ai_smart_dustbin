/*
  smart_dustbin.ino
  AI Smart Dustbin – Arduino Sketch
  ===================================
  Hardware:
    Arduino UNO
    HC-SR04 Ultrasonic Sensor

  Wiring:
    HC-SR04 VCC  → Arduino 5V
    HC-SR04 GND  → Arduino GND
    HC-SR04 TRIG → Arduino D9
    HC-SR04 ECHO → Arduino D10

  Output (Serial, 9600 baud):
    DISTANCE:<cm>,FILL:<percent>
    Example: DISTANCE:25.42,FILL:15.27

  The Python backend parses this exact format.
  Do NOT change the output format without updating serial_reader.py.
*/

// ---------------------------------------------------------------------------
// Configuration – change BIN_HEIGHT to match your physical dustbin depth (cm)
// ---------------------------------------------------------------------------
const float BIN_HEIGHT = 30.0;   // centimetres from sensor to bin bottom

// ---------------------------------------------------------------------------
// Pin assignments
// ---------------------------------------------------------------------------
const int TRIG_PIN = 9;
const int ECHO_PIN = 10;

// ---------------------------------------------------------------------------
// Timing
// ---------------------------------------------------------------------------
const unsigned long SEND_INTERVAL_MS = 1000;  // send one reading per second
unsigned long lastSendTime = 0;

// ---------------------------------------------------------------------------
// HC-SR04 constants
// ---------------------------------------------------------------------------
// Speed of sound at ~20°C: 343 m/s = 0.0343 cm/µs
// Round-trip: divide by 2
const float SOUND_CM_PER_US = 0.0343 / 2.0;

// Maximum echo wait (timeout) in microseconds
// At 30 cm max range, round-trip = ~1748 µs. 30 000 µs is a safe upper bound.
const unsigned long ECHO_TIMEOUT_US = 30000;


void setup() {
  Serial.begin(9600);
  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);
  digitalWrite(TRIG_PIN, LOW);
}


float measureDistanceCm() {
  // --- Trigger pulse: LOW 2µs, HIGH 10µs, LOW ---
  digitalWrite(TRIG_PIN, LOW);
  delayMicroseconds(2);
  digitalWrite(TRIG_PIN, HIGH);
  delayMicroseconds(10);
  digitalWrite(TRIG_PIN, LOW);

  // --- Measure echo pulse duration ---
  unsigned long duration = pulseIn(ECHO_PIN, HIGH, ECHO_TIMEOUT_US);

  // pulseIn returns 0 on timeout (no object detected or sensor error)
  if (duration == 0) {
    return -1.0;  // sentinel: invalid / out-of-range
  }

  return (float)duration * SOUND_CM_PER_US;
}


void loop() {
  unsigned long now = millis();

  if (now - lastSendTime >= SEND_INTERVAL_MS) {
    lastSendTime = now;

    float distance = measureDistanceCm();

    // Handle sensor timeout / invalid reading
    if (distance < 0) {
      // Do not send a line – Python will simply receive nothing this second.
      return;
    }

    // Clamp distance to valid range [0, BIN_HEIGHT]
    if (distance > BIN_HEIGHT) distance = BIN_HEIGHT;
    if (distance < 0.0)        distance = 0.0;

    // Fill percentage: sensor at top measures empty space.
    // When distance = BIN_HEIGHT → bin is empty (0%).
    // When distance = 0          → bin is full (100%).
    float fillPercent = ((BIN_HEIGHT - distance) / BIN_HEIGHT) * 100.0;

    // Clamp to [0, 100]
    if (fillPercent < 0.0)   fillPercent = 0.0;
    if (fillPercent > 100.0) fillPercent = 100.0;

    // Send in the expected machine-readable format
    Serial.print("DISTANCE:");
    Serial.print(distance, 2);
    Serial.print(",FILL:");
    Serial.println(fillPercent, 2);
  }
}
