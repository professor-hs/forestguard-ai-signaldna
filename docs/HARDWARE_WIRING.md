# Hardware Wiring & Prototype Architecture

## Prototype Node (ESP32-CAM Class)
Firmware location: `firmware/esp32_cam_node/esp32_cam_node.ino`

| Peripheral | ESP32-CAM Pin (Prototype) | Purpose | Explicit Limitation |
| --- | --- | --- | --- |
| HC-SR501 PIR Motion | GPIO 13 (Input) | Low-power movement wake trigger | Motion only; does not identify species |
| HC-SR04 Ultrasonic | GPIO 14 (TRIG), GPIO 15 (ECHO via 3.3V divider) | Short-range proximity check (<350 cm) | Distance only; cannot identify species or health |
| Sound-Level Module (AO) | GPIO 34 (ADC1) | Acoustic intensity wake trigger | Loudness only; does not classify species |
| Battery Voltage Divider | GPIO 35 (ADC1) | Battery % telemetry & 20% cutoff | Requires calibration per battery pack |
| Solar Panel + MPPT/TP4056 + LiFePO4/Li-Ion | 5V Regulator -> 5V / GND | Off-grid power | Size panel/battery for monsoon cloud cover |
| Optional I2S Mic (INMP441) / BME280 / GPS | Dedicated ESP32-S3 or Raspberry Pi Zero 2 W | Full 16 kHz audio recording, temp/humidity, node GPS | GPS indicates node location, not exact animal location |

## Recommended Production Upgrade Path
For continuous multi-month field deployment with on-device ML inference, upgrade from ESP32-CAM to **ESP32-S3** (for low-power audio + LoRaWAN) or **Raspberry Pi Zero 2 W / Jetson Orin Nano** (for local PyTorch/ONNX audio+vision inference, SD ring buffer, and LTE/LoRa backhaul).
