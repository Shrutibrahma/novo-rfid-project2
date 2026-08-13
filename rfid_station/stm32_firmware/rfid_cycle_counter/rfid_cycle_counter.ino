/*
 * Nucleo-G474RE + RC522 RFID Cycle Counter
 * Board: STM32 Nucleo-G474RE (MB2046B)
 *
 * Wiring — Nucleo Arduino headers → RC522:
 *   3.3V (CN7 pin 16)  → VCC
 *   GND  (CN7 pin 20)  → GND
 *   D13  (PA5 / SCK)   → SCK
 *   D12  (PA6 / MISO)  → MISO
 *   D11  (PA7 / MOSI)  → MOSI
 *   D10  (PB6 / CS)    → SDA
 *   D9   (PC7 / RST)   → RST
 *   IRQ  → (not connected)
 *
 * Serial output at 115200 baud over the ST-Link USB (built-in):
 *   RFID_READY                     (on boot)
 *   RFID:<hex_uid>:<millis>        (on each tap)
 *   HEARTBEAT:<millis>             (every 5s, so PC knows we're alive)
 *
 * Arduino IDE setup:
 *   1. File → Preferences → Additional Boards URLs, add:
 *      https://github.com/stm32duino/BoardManagerFiles/raw/main/package_stmicroelectronics_index.json
 *   2. Tools → Board → Boards Manager → "STM32 MCU based boards" → Install
 *   3. Tools → Board → STM32 boards → Nucleo-64
 *   4. Tools → Board part → Nucleo G474RE
 *   5. Tools → Upload method → STM32CubeProgrammer (SWD)
 *   6. Sketch → Include Library → Manage Libraries → "MFRC522" by miguelbalboa → Install
 *   7. Click Upload
 *
 * The Nucleo's ST-Link creates a virtual COM port automatically.
 * No extra USB-serial adapter needed — just plug in the USB cable.
 */

#include <SPI.h>
#include <MFRC522.h>

// Nucleo-G474RE Arduino header pin mapping
#define SS_PIN   PB6    // D10 on Nucleo Arduino header
#define RST_PIN  PC7    // D9 on Nucleo Arduino header

#define DEBOUNCE_MS        2000   // ignore same card within 2 seconds
#define HEARTBEAT_INTERVAL 5000   // heartbeat every 5 seconds

MFRC522 rfid(SS_PIN, RST_PIN);

static uint8_t  lastUid[4] = {0};
static uint32_t lastTapMs   = 0;
static uint32_t lastHbMs    = 0;
static uint32_t tapCount    = 0;

void setup() {
    // Nucleo-G474RE: Serial talks over the ST-Link USB virtual COM port
    Serial.begin(115200);
    delay(500);   // give UART time to settle — no blocking wait

    SPI.begin();
    rfid.PCD_Init();
    delay(100);

    byte ver = rfid.PCD_ReadRegister(MFRC522::VersionReg);
    Serial.print("RC522 v=0x");
    Serial.println(ver, HEX);

    // Self-test: version should be 0x91 (v1.0) or 0x92 (v2.0)
    if (ver == 0x91 || ver == 0x92) {
        Serial.println("RC522 OK");
    } else if (ver == 0x00 || ver == 0xFF) {
        Serial.println("RC522 ERROR: check wiring! (got 0x00 or 0xFF)");
    } else {
        Serial.print("RC522 UNKNOWN version: 0x");
        Serial.println(ver, HEX);
    }

    Serial.println("RFID_READY");
}

void loop() {
    uint32_t now = millis();

    // Heartbeat so the PC knows we're connected
    if (now - lastHbMs >= HEARTBEAT_INTERVAL) {
        byte ver = rfid.PCD_ReadRegister(MFRC522::VersionReg);
        Serial.print("HEARTBEAT:");
        Serial.print(now);
        Serial.print(" RC522_VER:0x");
        Serial.println(ver, HEX);
        lastHbMs = now;
    }

    // Check for new card
    if (!rfid.PICC_IsNewCardPresent()) return;
    if (!rfid.PICC_ReadCardSerial())   return;

    // Extract 4-byte UID
    uint8_t uid[4];
    for (int i = 0; i < min((uint8_t)4, rfid.uid.size); i++)
        uid[i] = rfid.uid.uidByte[i];

    // Debounce: same card within 2s → skip
    bool sameCard = true;
    for (int i = 0; i < 4; i++) {
        if (uid[i] != lastUid[i]) { sameCard = false; break; }
    }
    if (sameCard && (now - lastTapMs) < DEBOUNCE_MS) {
        rfid.PICC_HaltA();
        rfid.PCD_StopCrypto1();
        return;
    }

    // Record and send
    memcpy(lastUid, uid, 4);
    lastTapMs = now;
    tapCount++;

    char buf[48];
    snprintf(buf, sizeof(buf), "RFID:%02X%02X%02X%02X:%lu",
             uid[0], uid[1], uid[2], uid[3], now);
    Serial.println(buf);

    rfid.PICC_HaltA();
    rfid.PCD_StopCrypto1();
}
