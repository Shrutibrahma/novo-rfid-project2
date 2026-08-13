import serial, time

print("Opening COM3...")
s = serial.Serial('COM3', 115200, timeout=2)
print("Port opened!")
print()
print(">>> PRESS THE BLACK RESET BUTTON ON THE NUCLEO BOARD NOW <<<")
print("    (the small black button on the board, labeled RESET or B2)")
print()
print("Waiting for startup messages...")
print("-" * 50)

start = time.time()
while time.time() - start < 12:
    line = s.readline().decode('utf-8', errors='ignore').strip()
    if line:
        print(line)

s.close()
print("-" * 50)
print("Done.")
input("Press Enter to exit.")
