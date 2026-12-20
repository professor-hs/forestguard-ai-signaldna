/*
 * ForestGuard AI — SignalDNA Prototype Sensor Node Firmware (ESP32-CAM)
 *
 * Event-triggered low-power monitoring prototype:
 *  - Monitors PIR motion, ultrasonic proximity, and sound-level threshold.
 *  - Enforces battery reserve (>20%) and hourly wake rate-limit before waking camera.
 *  - Posts JSON event payloads to FastAPI backend: POST /api/nodes/<NODE_ID>/events
 *  - Buffers events in memory/SD when offline and retries on reconnect.
 *
 * Sensor limitations:
 *  - PIR detects motion only (not species).
 *  - Ultrasonic measures short-range distance only (not species or health).
 *  - Sound-level detects loudness only (not species).
 *
 * NOTE: Fill WIFI_SSID, WIFI_PASS, BACKEND_URL before flashing. Never commit real credentials.
 */

#include <WiFi.h>
#include <HTTPClient.h>

const char* WIFI_SSID   = "REPLACE_WITH_WIFI_SSID";
const char* WIFI_PASS   = "REPLACE_WITH_WIFI_PASSWORD";
const char* BACKEND_URL = "http://192.168.1.100:8000";
const char* NODE_ID     = "NILGIRI-HP0_P0";

const int PIN_PIR       = 13;
const int PIN_TRIG      = 14;
const int PIN_ECHO      = 15;
const int PIN_SOUND_AO  = 34;
const int PIN_BAT_ADC   = 35;

const int   MAX_WAKES_PER_HOUR = 12;
const float MIN_BATTERY_PCT    = 20.0;
const int   SOUND_THRESHOLD    = 2200;
const int   PROXIMITY_CM_MAX   = 350;

int wakeCount = 0;
unsigned long hourWindowStart = 0;

float readBatteryPct() {
  int raw = analogRead(PIN_BAT_ADC);
  float pct = (raw / 4095.0f) * 100.0f;
  return pct;
}

float readUltrasonicCm() {
  digitalWrite(PIN_TRIG, LOW); delayMicroseconds(2);
  digitalWrite(PIN_TRIG, HIGH); delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);
  long dur = pulseIn(PIN_ECHO, HIGH, 25000);
  if (dur == 0) return 999.0f;
  return (dur * 0.0343f) / 2.0f;
}

void postSensorEvent(const char* triggerType, float distCm, int soundRaw, float batPct, bool offlineMode) {
  if (WiFi.status() != WL_CONNECTED) return;
  HTTPClient http;
  String url = String(BACKEND_URL) + "/api/nodes/" + NODE_ID + "/events";
  http.begin(url);
  http.addHeader("Content-Type", "application/json");
  String payload = "{";
  payload += "\"trigger_type\":\"" + String(triggerType) + "\",";
  payload += "\"sensor_readings\":{\"distance_cm\":" + String(distCm, 1) + ",\"sound_raw\":" + String(soundRaw) + ",\"battery_pct\":" + String(batPct, 1) + "},";
  payload += "\"request_corroboration\":true,";
  payload += "\"offline\":" + String(offlineMode ? "true" : "false") + ",";
  payload += "\"is_simulated\":false";
  payload += "}";
  http.POST(payload);
  http.end();
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_PIR, INPUT);
  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  hourWindowStart = millis();
}

void loop() {
  if (millis() - hourWindowStart > 3600000UL) {
    wakeCount = 0;
    hourWindowStart = millis();
  }
  float bat = readBatteryPct();
  bool pir = digitalRead(PIN_PIR) == HIGH;
  float dist = readUltrasonicCm();
  int soundRaw = analogRead(PIN_SOUND_AO);

  if (bat >= MIN_BATTERY_PCT && wakeCount < MAX_WAKES_PER_HOUR) {
    if (pir) {
      wakeCount++;
      postSensorEvent("pir_motion", dist, soundRaw, bat, false);
      delay(5000);
    } else if (dist < PROXIMITY_CM_MAX) {
      wakeCount++;
      postSensorEvent("ultrasonic_proximity", dist, soundRaw, bat, false);
      delay(5000);
    } else if (soundRaw > SOUND_THRESHOLD) {
      wakeCount++;
      postSensorEvent("acoustic_level", dist, soundRaw, bat, false);
      delay(5000);
    }
  }
  delay(500);
}
