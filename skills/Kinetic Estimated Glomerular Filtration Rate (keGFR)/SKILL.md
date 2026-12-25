---
name: Kinetic Estimated Glomerular Filtration Rate (keGFR)
description: Estimates GFR in patients with acutely changing creatinine, accounting for non-steady-state conditions to provide a more accurate reflection of true renal function during AKI.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to retrieve demographics, serial creatinine values, and weight from the EHR.
outputs:
  - name: keGFR
    type: float
    description: Kinetic estimated GFR in mL/min/1.73m², reflecting true GFR under non-steady-state conditions.
  - name: static_eGFR_Cr1
    type: float
    description: Static MDRD eGFR at the first creatinine measurement (mL/min/1.73m²).
  - name: static_eGFR_Cr2
    type: float
    description: Static MDRD eGFR at the second creatinine measurement (mL/min/1.73m²).
  - name: eGFR_avg
    type: float
    description: Estimates true GFR in patients with acutely changing creatinine using the Chen (2013) kinetic eGFR formula, accounting for non-steady-state conditions.
---

# Kinetic Estimated Glomerular Filtration Rate (keGFR)

## Description
The Kinetic Estimated Glomerular Filtration Rate (keGFR) estimates true GFR in patients with acutely changing serum creatinine. Standard eGFR equations (MDRD, CKD-EPI) assume steady-state creatinine production and clearance. When creatinine is rapidly rising (AKI) or falling (recovering), static eGFR overestimates or underestimates true GFR. The keGFR corrects for this by incorporating the rate of creatinine change, volume of distribution, and creatinine generation rate.

## Clinical Use Case
- Differentiating AKI superimposed on CKD from stable CKD
- Guiding medication dosing when renal function is actively changing
- Assessing true renal clearance when creatinine is in flux
- Determining whether standard eGFR can be trusted for clinical decisions

## Calculation Steps
1. **Retrieve serial creatinine values**: Identify two serum creatinine measurements (Cr1 and Cr2) with their timestamps from the EHR laboratory results.
2. **Calculate time interval**: Compute Δt in days between the two measurements.
3. **Compute static eGFR at each creatinine**: Use the MDRD equation: eGFR = 175 × Cr^(-1.154) × Age^(-0.203) × [0.742 if female] × [1.212 if Black].
4. **Average static eGFR**: eGFR_avg = (eGFR_Cr1 + eGFR_Cr2) / 2
5. **Calculate volume of distribution**: Vd = 0.6 × weight(kg) × 10 (in dL, for males; use 0.55 for females)
6. **Compute creatinine generation rate**: G_ss = eGFR_avg × Cr_avg × 14.4 (mg/day), where Cr_avg = (Cr1 + Cr2) / 2
7. **Compute accumulation rate**: Accumulation = Vd(dL) × (Cr2 - Cr1) / Δt(days) (mg/day)
8. **Calculate keGFR**: keGFR = eGFR_avg × (1 - Accumulation / G_ss)

## Interpretation
- **keGFR < static eGFR**: Creatinine is rising → true GFR is worse than static eGFR suggests → AKI is active and worsening
- **keGFR > static eGFR**: Creatinine is falling → true GFR is better than static eGFR suggests → renal recovery underway
- **keGFR ≈ static eGFR**: Creatinine is stable → static eGFR is reliable
- Use keGFR for medication dosing decisions when function is dynamically changing
- Compare keGFR with measured creatinine clearance for validation when available

## References
- Chen S. Retooling the creatinine clearance equation to estimate kinetic GFR when the plasma creatinine concentration is changing. Kidney Int. 2013;83(5):899-906.
- MDCalc: Kinetic Estimated Glomerular Filtration Rate (keGFR). https://www.mdcalc.com/calc/10191/kinetic-estimated-glomerular-filtration-rate-kegfr

## How to Run
bash
python "Kinetic Estimated Glomerular Filtration Rate (keGFR)/scripts/main.py" --patient_id <PATIENT_ID>

# With overrides for non-steady-state calculations:
python "Kinetic Estimated Glomerular Filtration Rate (keGFR)/scripts/main.py" --patient_id <PATIENT_ID> --age 76 --cr1 1.3 --cr2 1.8 --delta_t_hours 36 --weight 66.4

# Note on --weight: For obese patients (BMI > 30), use Adjusted Body Weight (AdjBW) for Vd calculation
# rather than actual weight. AdjBW = IBW + 0.4 × (Actual BW - IBW). Using actual weight in obese patients
# overestimates Vd, overestimates Cr accumulation, and underestimates keGFR.
