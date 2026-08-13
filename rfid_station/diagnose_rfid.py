"""
RFID Wire Diagnostic — reads live RC522 version register from STM32 heartbeat.
Follow the on-screen instructions to test each wire one by one.
"""
import serial, time, sys

PORT = "COM3"
BAUD = 115200

print("=" * 52)
print("  RFID WIRE DIAGNOSTIC")
print("=" * 52)
print()
print("This script watches the RC522 version register.")
print("0xFF = wire broken / floating")
print("0x00 = shorted to GND")
print("0x92 = RC522 talking perfectly!")
print()

try:
    s = serial.Serial(PORT, BAUD, timeout=6)
except Exception as e:
    print(f"Cannot open {PORT}: {e}")
    input("Press Enter to exit.")
    sys.exit(1)

print(f"Connected to {PORT}. Monitoring...\n")

# ── Step-by-step tests ────────────────────────────────────────────
tests = [
    {
        "title": "TEST 1 — MISO wire (Nucleo D12 ↔ RC522 MISO)",
        "instruction": (
            "Grab a spare jumper wire.\n"
            "Touch one end to the RC522 MISO pin.\n"
            "Touch the other end to RC522 GND.\n"
            "Hold it there and watch the reading below."
        ),
        "expect_change": "If version changes from 0xFF → 0x00 : MISO wire IS connected ✓\n"
                         "If it stays 0xFF                    : MISO wire is NOT reaching D12 ✗"
    },
    {
        "title": "TEST 2 — SDA/CS wire (Nucleo D10 ↔ RC522 SDA)",
        "instruction": (
            "Remove the short from TEST 1.\n"
            "Now touch RC522 SDA pin to RC522 GND with a spare wire.\n"
            "(SDA must go LOW for SPI to work — this simulates it)"
        ),
        "expect_change": "If version changes at all          : SDA path confirmed ✓\n"
                         "If nothing changes                  : SDA wire may be missing ✗"
    },
    {
        "title": "TEST 3 — SCK wire (Nucleo D13 ↔ RC522 SCK)",
        "instruction": (
            "Remove the short from TEST 2.\n"
            "Touch RC522 SCK pin to RC522 GND with a spare wire.\n"
        ),
        "expect_change": "Any change at all means SCK is connected ✓"
    },
]

def read_version(duration=7):
    """Read heartbeat lines for `duration` seconds, return last seen version."""
    last_ver = None
    deadline = time.time() + duration
    while time.time() < deadline:
        try:
            line = s.readline().decode("utf-8", errors="ignore").strip()
        except:
            break
        if not line:
            continue
        print(f"  [{time.strftime('%H:%M:%S')}]  {line}")
        if "RC522_VER" in line:
            ver = line.split("RC522_VER:")[-1].strip()
            last_ver = ver
    return last_ver

# ── Baseline ──────────────────────────────────────────────────────
print("BASELINE — reading version with NO extra wires (just watch):")
print("-" * 52)
baseline = read_version(7)
print(f"\nBaseline version: {baseline}\n")

# ── Run each test ─────────────────────────────────────────────────
for i, test in enumerate(tests):
    print("=" * 52)
    print(f"  {test['title']}")
    print("=" * 52)
    print()
    print(test["instruction"])
    print()
    input("  → Press Enter when wire is in place, then watch for ~10 seconds...")
    print()
    ver = read_version(10)
    print()
    print(f"  Version seen: {ver}")
    print()
    print(f"  {test['expect_change']}")
    print()
    input("  → Note the result above. Press Enter for next test...")
    print()

print("=" * 52)
print("  DONE — tell Claude what changed in each test")
print("=" * 52)
s.close()
input("Press Enter to exit.")
