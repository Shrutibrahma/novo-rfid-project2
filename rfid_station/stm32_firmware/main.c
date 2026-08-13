/*
 * Nucleo-G474RE + RC522 RFID Cycle Counter — STM32CubeIDE version
 *
 * If using Arduino IDE, use rfid_cycle_counter.ino instead (much easier).
 * This file is for STM32CubeIDE / bare-metal development.
 *
 * Board: NUCLEO-G474RE (MB2046B) — STM32G474RET6
 *
 * Wiring (Nucleo Arduino headers → RC522):
 *   3.3V (CN7 pin 16)  → VCC
 *   GND  (CN7 pin 20)  → GND
 *   D13  (PA5)          → SCK
 *   D12  (PA6)          → MISO
 *   D11  (PA7)          → MOSI
 *   D10  (PB6)          → SDA (CS)
 *   D9   (PC7)          → RST
 *
 * Serial goes over the ST-Link USB (LPUART1 on PA2/PA3).
 *
 * For CubeIDE:
 *   1. New project → Board Selector → NUCLEO-G474RE
 *   2. Enable SPI1 (PA5/PA6/PA7), LPUART1 (default for Nucleo VCP)
 *   3. Configure PB6 as GPIO_Output (CS), PC7 as GPIO_Output (RST)
 *   4. Generate code, replace main.c with this file
 */

/* This is a reference for CubeIDE users.
 * The Arduino IDE version (rfid_cycle_counter.ino) is recommended
 * for faster setup — it handles all the HAL/clock config automatically.
 *
 * See rfid_cycle_counter.ino for the complete working implementation.
 */
