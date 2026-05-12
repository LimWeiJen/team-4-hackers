#include "MotorDrivers.h"
#include "RobotActions.h"

// ==========================================
// ARDUINO MEGA PIN CONFIGURATION
// Wiring is shared with the "ps2 controller" firmware.
// Both sketches target the same Arduino Mega and the same harness.
// ==========================================
// --- L298N (Drive Motors) ---
// Note: ENA/ENB must be on PWM-capable pins (Mega has PWM on 2-13, 44-46)
#define L298N_ENA 5
#define L298N_IN1 30
#define L298N_IN2 32

#define L298N_ENB 6
#define L298N_IN3 34
#define L298N_IN4 36

// --- MOSFET (Heavy Elevator Motor) ---
#define MOSFET_EN   38
#define MOSFET_PWM1 7  // Must be PWM
#define MOSFET_PWM2 8  // Must be PWM

// --- A4988 (Stepper Motor) ---
#define A4988_STEP A0
#define A4988_DIR  A1
#define A4988_EN   A2

// --- ENCODERS (CRITICAL: 'A' Pins MUST be on Interrupts) ---
// Mega Interrupt pins are: 2, 3, 18, 19, 20, 21
#define ENC_L_A 18 // Interrupt 5
#define ENC_L_B 22

#define ENC_R_A 19 // Interrupt 4
#define ENC_R_B 24

#define ENC_H_A 20 // Interrupt 3
#define ENC_H_B 26

// --- RESERVED FOR PS2 RECEIVER (used by the "ps2 controller" firmware) ---
// Do NOT reassign pins 40, 42, 44, 46 in this sketch so the harness stays
// compatible with the PS2 build: DAT=40, CMD=42, ATT=44, CLK=46.

// --- Instantiations ---
L298N_Motor  motorLeft(L298N_ENA, L298N_IN1, L298N_IN2);
L298N_Motor  motorRight(L298N_ENB, L298N_IN3, L298N_IN4);
MOSFET_Motor heavyMotor(MOSFET_EN, MOSFET_PWM1, MOSFET_PWM2);
A4988_Stepper stepperMotor(A4988_STEP, A4988_DIR, A4988_EN);

// --- Global Volatile Variables for Interrupts ---
volatile long ticksLeft = 0;
volatile long ticksRight = 0;
volatile long ticksHeavy = 0;

// --- ISRs (Standard Arduino Format - No IRAM_ATTR needed) ---
void isr_left() {
  if (digitalRead(ENC_L_B) == HIGH) ticksLeft++;
  else ticksLeft--;
}

void isr_right() {
  if (digitalRead(ENC_R_B) == HIGH) ticksRight++;
  else ticksRight--;
}

void isr_heavy() {
  if (digitalRead(ENC_H_B) == HIGH) ticksHeavy++;
  else ticksHeavy--;
}

void setup() {
  // 115200 Baud for zero-latency Raspberry Pi comms
  Serial.begin(115200); 
  
  motorLeft.begin(); 
  motorRight.begin(); 
  heavyMotor.begin(); 
  stepperMotor.begin();

  // Setup Encoders (Internal Pullups)
  pinMode(ENC_L_A, INPUT_PULLUP); pinMode(ENC_L_B, INPUT_PULLUP);
  pinMode(ENC_R_A, INPUT_PULLUP); pinMode(ENC_R_B, INPUT_PULLUP);
  pinMode(ENC_H_A, INPUT_PULLUP); pinMode(ENC_H_B, INPUT_PULLUP);

  // Attach Standard Mega Hardware Interrupts
  attachInterrupt(digitalPinToInterrupt(ENC_L_A), isr_left, RISING);
  attachInterrupt(digitalPinToInterrupt(ENC_R_A), isr_right, RISING);
  attachInterrupt(digitalPinToInterrupt(ENC_H_A), isr_heavy, RISING);

  // Initialize your tuned PID constants
  heavyMotor.setPIDConstants(1.5, 0.2, 0.05); 
}

void loop() {
  // 1. CONSTANT BACKGROUND TASKS (The Muscle)
  heavyMotor.computePID(ticksHeavy);
  stepperMotor.update();

  // 2. CHECK FOR NEW COMMANDS FROM RASPBERRY PI
  if (Serial.available() > 0) {
    String incomingStr = Serial.readStringUntil('\n');
    incomingStr.trim(); 

    int colonIndex = incomingStr.indexOf(':');
    
    if (colonIndex > 0) {
      String action = incomingStr.substring(0, colonIndex);
      String valueStr = incomingStr.substring(colonIndex + 1);
      float value = valueStr.toFloat();

      if (action == "MOVE") {
        initiateMove(value);
      } 
      else if (action == "TURN") {
        initiateTurn(value);
      } 
      else if (action == "ELEVATOR") {
        moveElevatorByMargin(value);
      }
      else if (action == "GRIPPER") {
        if (valueStr == "CLAMP") setGripperState(true);
        else if (valueStr == "RELEASE") setGripperState(false);
      }
    }
  }

  // 3. REPORT BACK TO RASPBERRY PI WHEN FINISHED
  if (isMovingStraight && checkMoveComplete()) {
    Serial.println("DONE");
  }
  
  if (isTurning && checkTurnComplete()) {
    Serial.println("DONE");
  }
  
  if (isElevatorMoving && checkElevatorComplete()) {
    Serial.println("DONE");
  }
}