---
name: Endotracheal Tube (ETT) Depth and Tidal Volume Calculator
description: Estimates ETT size, depth of optimal ETT placement, and target tidal volume for mechanically ventilated patients (adults and pediatrics), with APLS weight estimation fallback for pediatric patients.
inputs:
  - name: height_cm
    type: float
    description: Patient height in centimeters
  - name: gender
    type: string
    description: Patient gender (Male or Female)
  - name: age_years
    type: integer
    description: Patient age in years (used for pediatric ETT depth and size calculation)
  - name: weight_kg
    type: float
    description: Patient actual body weight in kg (used for pediatric tidal volume; if unavailable, estimated via APLS formula)
outputs:
  - name: ett_depth_cm
    type: float
    description: Recommended ETT insertion depth at the lips in cm (primary formula)
  - name: ett_depth_alt_cm
    type: float
    description: Alternative ETT insertion depth using 3x ETT ID formula (pediatric only)
  - name: ett_size_cuffed_mm
    type: float
    description: Recommended cuffed ETT size in mm internal diameter (pediatric only)
  - name: ett_size_uncuffed_mm
    type: float
    description: Recommended uncuffed ETT size in mm internal diameter (pediatric only)
  - name: tidal_volume_low_ml
    type: float
    description: Lower bound of target tidal volume in mL (6 mL/kg)
  - name: tidal_volume_high_ml
    type: float
    description: Upper bound of target tidal volume in mL (8-10 mL/kg)
  - name: tidal_volume_protective_high_ml
    type: float
    description: Upper bound of lung-protective tidal volume in mL (8 mL/kg, preferred for TBI/ARDS)
  - name: patient_type
    type: string
    description: Whether the patient is Pediatric or Adult
---

# Endotracheal Tube (ETT) Depth and Tidal Volume Calculator

## Description
This calculator estimates the optimal endotracheal tube (ETT) size, insertion depth at the lips, and the lung-protective tidal volume range for mechanically ventilated patients, supporting both **adult** and **pediatric** populations with age-appropriate formulas. When actual body weight is unavailable for pediatric patients, the APLS weight estimation formula is used as a fallback.

## Clinical Use Case
Used during endotracheal intubation and mechanical ventilation to:
- Select appropriate ETT size (pediatric)
- Ensure correct ETT positioning (avoiding right mainstem intubation or accidental extubation)
- Set lung-protective tidal volumes based on appropriate weight metric
- **Pediatric patients (<16 years):** Uses actual body weight (or APLS estimate) for tidal volume and age-based ETT depth/size formulas
- **Adult patients (≥16 years):** Uses ARDSNet Predicted Body Weight (PBW) and height-based ETT depth formula

## Calculation Steps

### Pediatric Patients (age < 16 years)

#### 1. ETT Size
- **Cuffed ETT ID (mm)** = (Age / 4) + 3.5
- **Uncuffed ETT ID (mm)** = (Age / 4) + 4.0

#### 2. ETT Depth at the Lips
- **Primary: ETT Depth (cm)** = (Age / 2) + 12
- **Alternative: ETT Depth (cm)** = 3 × ETT internal diameter (mm)
- These are standard pediatric formulas for estimating the depth from the lips to the mid-tracheal position

#### 3. Weight Estimation (when actual weight unavailable)
- Uses APLS (Advanced Paediatric Life Support) formulas:
  - Age 1–5 years: Weight = (Age + 4) × 2 kg
  - Age 6–12 years: Weight = (3 × Age) + 7 kg
  - Age 13–15 years: Weight = 3.5 × Age kg

#### 4. Target Tidal Volume Range
- Based on **actual body weight** (or APLS estimate):
  - **General range:** 6–10 mL/kg × weight
  - **Lung-protective range (preferred for TBI/ARDS):** 6–8 mL/kg × weight

### Adult Patients (age ≥ 16 years)

#### 1. Predicted Body Weight (PBW)
Based on the ARDSNet / NIH NHLBI ARDS Network formula:
- **Males:** PBW (kg) = 50 + 0.91 × (Height in cm − 152.4)
- **Females:** PBW (kg) = 45.5 + 0.91 × (Height in cm − 152.4)

#### 2. Target Tidal Volume Range
- **Lower bound:** 6 mL/kg × PBW
- **Upper bound:** 8 mL/kg × PBW

#### 3. ETT Depth at the Lips
Based on the Chula rule (Techanivate formula):
- **ETT Depth (cm)** = (Height in cm / 10) + 5

## Interpretation
- **ETT Depth:** The calculated depth positions the ETT tip in the mid-trachea. ETT position must always be confirmed with a chest radiograph.
- **Pediatric Tidal Volume:** 6–8 mL/kg actual body weight is preferred for lung-protective ventilation, especially in TBI/ARDS. 6–10 mL/kg is acceptable as a general range.
- **Weight Estimation:** When actual weight is unavailable, APLS estimates provide reasonable initial values but should be replaced with measured weight as soon as possible.
- **Adult Tidal Volume:** 6–8 mL/kg PBW is generally safe for lung-protective ventilation. Lower values (6 mL/kg) are preferred in ARDS.

## How to Run
bash
python "Endotracheal Tube (ETT) Depth and Tidal Volume Calculator/scripts/main.py" --patient_id <PATIENT_ID>


## References
- ARDS Network. Ventilation with lower tidal volumes as compared with traditional tidal volumes for acute lung injury and the acute respiratory distress syndrome. N Engl J Med. 2000;342(18):1301-1308.
- Techanivate A, Rodanant O, Kiatkungwangkrai P. Tracheal tube depth in adult patients: a comparison between Chula formula and standard technique. J Med Assoc Thai. 2007;90(4):703-708.
- MDCalc: Endotracheal Tube (ETT) Depth and Tidal Volume Calculator. https://www.mdcalc.com/calc/3928/endotracheal-tube-ett-depth-tidal-volume-calculator
- Pediatric ETT depth formula: (Age/2) + 12. ATS Clinical Practice Guidelines.
- APLS weight estimation: Advanced Paediatric Life Support, 6th Edition. Wiley-Blackwell.
