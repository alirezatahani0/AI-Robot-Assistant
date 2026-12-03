#include <Arduino.h>

// On most ESP32 DevKits the blue LED is on GPIO 2 (also the LCD DC pin).
static constexpr int LED_PIN = 2;

void setup() {
  pinMode(LED_PIN, OUTPUT);
  Serial.begin(115200);
  Serial.println("blink: ok");
}

void loop() {
  digitalWrite(LED_PIN, HIGH);
  delay(500);
  digitalWrite(LED_PIN, LOW);
  delay(500);
}
