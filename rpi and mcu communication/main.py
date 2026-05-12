import serial
import time

# --- Configuration ---
# Update this to match your ESP32's port
SERIAL_PORT = '/dev/ttyUSB0' 
BAUD_RATE = 115200

print(f"Connecting to MEGA on {SERIAL_PORT}...")
try:
    esp32 = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=1)
    time.sleep(2) # Give the ESP32 a moment to reset after connecting
    print("Connected successfully!\n")
except Exception as e:
    print(f"Failed to connect: {e}")
    exit()

# --- The Core Communication Function ---
def send_command_and_wait(command):
    """Sends a string to the ESP32 and blocks until 'DONE' is received."""
    print(f"Sending: {command}")
    
    # Send the command with a newline character so the ESP32 knows when to stop reading
    esp32.write(f"{command}\n".encode('utf-8'))
    
    # Wait for the ESP32 to finish the physical movement
    while True:
        if esp32.in_waiting > 0:
            response = esp32.readline().decode('utf-8').strip()
            if response == "DONE":
                print("-> Action Complete.\n")
                break
            else:
                # Print any debug messages the ESP32 sends
                print(f"[ESP32 Msg]: {response}")
        time.sleep(0.01) # Small sleep to prevent maxing out the Pi's CPU

# ==========================================
# THE AUTONOMOUS PLAYBOOK
# ==========================================
try:
    print("--- STARTING SEQUENCE ---")
    
    send_command_and_wait("MOVE:20.0")
    send_command_and_wait("TURN:-90.0")
    send_command_and_wait("MOVE:5.0")
    send_command_and_wait("ELEVATOR:-5.0")
    
    # For the gripper, we just send the command and wait 1.5s in Python
    print("Sending: GRIPPER:CLAMP")
    esp32.write(b"GRIPPER:CLAMP\n")
    time.sleep(1.5) 
    print("-> Clamping finished.\n")
    
    send_command_and_wait("ELEVATOR:5.0")
    send_command_and_wait("TURN:180.0")
    send_command_and_wait("MOVE:5.0")
    send_command_and_wait("TURN:90.0")
    send_command_and_wait("ELEVATOR:-5.0")
    
    print("Sending: GRIPPER:RELEASE")
    esp32.write(b"GRIPPER:RELEASE\n")
    time.sleep(1.5) 
    print("-> Unclamping finished.\n")

    print("--- SEQUENCE FINISHED ---")

except KeyboardInterrupt:
    print("\nSequence aborted by user.")
finally:
    esp32.close()
    print("Serial port closed.")