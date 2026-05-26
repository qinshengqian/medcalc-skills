---
name: Hemodynamics (Echo)
description: Calculates forward flow (SV, CO, CI via LVOT method) and diastolic filling pressures (E/e' ratio, estimated LAP, diastolic grade) from echocardiographic measurements, with BSA from height/weight and correlation with invasive hemodynamics (PCWP, CVP) when available.
inputs:
  - name: lvot_diameter_mm
    type: float
    description: LVOT diameter in millimeters
  - name: lvot_vti_cm
    type: float
    description: LVOT velocity-time integral in centimeters
  - name: heart_rate_bpm
    type: integer
    description: Heart rate in beats per minute
  - name: height_cm
    type: float
    description: Patient height in centimeters
  - name: weight_kg
    type: float
    description: Patient weight in kilograms
  - name: e_wave_velocity_m_s
    type: float
    description: Mitral inflow early diastolic (E) velocity in m/s (optional)
  - name: a_wave_velocity_m_s
    type: float
    description: Mitral inflow late diastolic (A) velocity in m/s (optional)
  - name: e_prime_velocity_cm_s
    type: float
    description: Mitral annular early diastolic (e') tissue velocity in cm/s (optional)
  - name: a_prime_velocity_cm_s
    type: float
    description: Mitral annular late diastolic (a') tissue velocity in cm/s (optional)
  - name: pcwp_mmhg
    type: float
    description: Pulmonary capillary wedge pressure in mmHg from PA catheter (optional)
  - name: cvp_mmhg
    type: float
    description: Central venous pressure in mmHg from PA catheter (optional)
outputs:
  - name: lvot_csa_cm2
    type: float
    description: LVOT cross-sectional area in cm²
  - name: stroke_volume_ml
    type: float
    description: Stroke volume in mL
  - name: cardiac_output_l_min
    type: float
    description: Cardiac output in L/min
  - name: bsa_m2
    type: float
    description: Body surface area in m² (Mosteller formula)
  - name: cardiac_index_l_min_m2
    type: float
    description: Cardiac index in L/min/m²
  - name: e_over_e_prime
    type: float
    description: E/e' ratio (estimated filling pressure index)
  - name: estimated_lap_mmhg
    type: float
    description: Estimated left atrial pressure in mmHg
  - name: diastolic_grade
    type: string
    description: Diastolic dysfunction grade (Normal, Grade I, II, III)
  - name: forrester_class
    type: string
    description: Forrester hemodynamic profile classification
---

# Hemodynamics (Echo)

## Description
Comprehensive echocardiographic hemodynamic assessment combining:
1. **Forward flow quantification** using the LVOT method (SV, CO, CI)
2. **Diastolic function assessment** using mitral inflow (E, A) and tissue Doppler (e', a') to estimate filling pressures via E/e' ratio
3. **Invasive correlation** with PA catheter data (PCWP, CVP) when available
4. **Hemodynamic profiling** via Forrester classification

## Clinical Use Case
Used to assess both forward flow and filling pressures in patients with heart failure, valvular disease, or shock. Essential for:
- Differentiating volume overload (high PCWP/high E/e') from preload inadequacy
- Determining whether diuresis vs. inotropes is the appropriate strategy
- Placing patients in Forrester hemodynamic categories to guide treatment
- Correlating echo-derived filling pressures with invasive measurements

## Calculation Steps

### Part A: Forward Flow (LVOT Method)
1. **Convert LVOT diameter** from mm to cm: d_cm = d_mm / 10
2. **Calculate LVOT cross-sectional area (CSA)**: CSA = π × (d_cm / 2)²
3. **Calculate Stroke Volume (SV)**: SV = CSA × VTI
4. **Calculate Cardiac Output (CO)**: CO = (SV × HR) / 1000
5. **Calculate BSA** using Mosteller formula: BSA = √(height_cm × weight_kg / 3600)
6. **Calculate Cardiac Index (CI)**: CI = CO / BSA

### Part B: Diastolic Function & Filling Pressures
7. **Calculate E/A ratio**: E/A = E_wave / A_wave (if both available)
8. **Calculate E/e' ratio**: E/e' = E_wave (m/s) / (e' (cm/s) / 100) — note unit conversion
   - Alternative: E/e' = E_wave (cm/s) / e' (cm/s) if both in cm/s
9. **Estimate LAP**: estimated_LAP ≈ 1.24 × E/e' + 1.9 (Nagueh formula)
10. **Diastolic Grade**:
    - Normal: E/e' < 8, E/A 0.8–2, e' > 10 cm/s
    - Grade I (impaired relaxation): E/e' 8–14, E/A < 0.8, e' < 8 cm/s
    - Grade II (pseudonormal): E/e' > 14, E/A 0.8–2, e' < 8 cm/s
    - Grade III (restrictive): E/e' > 14, E/A > 2, e' < 5 cm/s

### Part C: Invasive Correlation
11. Compare echo-estimated LAP with invasive PCWP
12. Assess right-heart filling (CVP) vs left-heart filling (PCWP)

### Part D: Forrester Classification
13. **Forrester Class** based on PCWP and CI:
    - I: PCWP ≤18, CI ≥2.2 (Dry-Warm)
    - II: PCWP >18, CI ≥2.2 (Wet-Warm)
    - III: PCWP ≤18, CI <2.2 (Dry-Cold)
    - IV: PCWP >18, CI <2.2 (Wet-Cold)

## Interpretation
- **Cardiac Index**:
  - >2.5 L/min/m²: Normal
  - 2.0–2.5 L/min/m²: Low-normal (may indicate compromised forward flow)
  - 1.5–2.0 L/min/m²: Moderately reduced (suggests significant perfusion impairment)
  - <1.5 L/min/m²: Severely reduced (cardiogenic shock range)
- **E/e' ratio**:
  - <8: Normal filling pressures
  - 8–14: Indeterminate / mildly elevated
  - >14: Elevated filling pressures (LAP > 15 mmHg likely)
- **Diastolic Grade**:
  - Grade I: Impaired relaxation — may benefit from preload optimization
  - Grade II: Pseudonormal — elevated filling pressures masked by high LA pressure
  - Grade III: Restrictive — severe diastolic dysfunction, poor prognosis
- **Forrester Class IV**: Congested + hypoperfused — requires both decongestion and inotropic/mechanical support

## References
- Otto CM. Textbook of Clinical Echocardiography. 6th ed. Elsevier, 2018.
- Nagueh SF et al. Recommendations for the evaluation of left ventricular diastolic function by echocardiography. JASE. 2016;29(4):277-314.
- Mosteller RD. Simplified calculation of body-surface area. N Engl J Med. 1987;317(17):1098.
- Forrester JS et al. Correlative classification of clinical and hemodynamic function after acute myocardial infarction. Am J Cardiol. 1977;39(2):137-145.

## How to Run

python scripts/main.py --patient_id <PATIENT_ID>
