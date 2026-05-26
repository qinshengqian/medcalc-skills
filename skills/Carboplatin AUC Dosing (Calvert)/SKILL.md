---
name: Carboplatin AUC Dosing (Calvert)
description: Calculates carboplatin dose using the Calvert formula (Dose = AUC × (GFR + 25)), selecting the lower of Cockcroft-Gault CrCl and kinetic eGFR (keGFR) for conservative dosing in patients with acutely declining renal function.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR system
  - name: target_auc
    type: float
    description: Target Area Under the Curve (AUC) for carboplatin exposure, typically 5 or 6
  - name: bsa_cap
    type: float
    description: Optional BSA cap value (e.g. 2.0). If provided and actual BSA exceeds cap, AUC is reduced by 1.
  - name: override_gfr
    type: float
    description: Optional override GFR value (e.g., externally calculated keGFR in mL/min). Script uses the lower of CrCl, computed keGFR, and this value.
  - name: scr_current
    type: float
    description: Optional override for current (most recent) SCr in mg/dL. Overrides database value and auto-sort logic. Use when the clinician knows the correct temporal ordering of SCr values.
  - name: scr_previous
    type: float
    description: Optional override for previous SCr in mg/dL. Overrides database value and auto-sort logic. Use when the clinician knows the correct temporal ordering of SCr values.
outputs:
  - name: crcl
    type: float
    description: Creatinine clearance estimated by Cockcroft-Gault equation (mL/min)
  - name: kegfr
    type: float
    description: Kinetic eGFR estimated by Chen method (mL/min), available when serial SCr data exists
  - name: gfr_selected
    type: float
    description: The GFR value selected for dosing (lowest of all candidates)
  - name: gfr_source
    type: string
    description: Which method provided the selected GFR
  - name: gfr_adjusted
    type: float
    description: GFR + 25 (the Calvert GFR adjustment)
  - name: dose_mg
    type: float
    description: Carboplatin dose in milligrams
  - name: auc_used
    type: float
    description: The AUC value actually used (may be reduced if BSA exceeds cap)
---

# Carboplatin AUC Dosing (Calvert)

## Description
Calculates the carboplatin dose using the Calvert formula, which accounts for renal function to individualize dosing. The formula is:

**Dose (mg) = AUC × (GFR + 25)**

For patients with acutely declining renal function (AKI), the script computes both:
- **Cockcroft-Gault CrCl** (static estimate using current SCr)
- **Kinetic eGFR (keGFR)** via the Chen method (dynamic estimate accounting for SCr trajectory)

The **lower** of these values is used for dosing, providing a conservative approach that protects against nephrotoxicity in patients whose kidneys are actively failing.

## Clinical Use Case
Used in oncology to determine the appropriate carboplatin dose for chemotherapy regimens. Carboplatin is primarily renally excreted, so dosing based on renal function (rather than BSA alone) reduces the risk of under-dosing or excess toxicity, particularly in patients with impaired kidney function.

In the setting of AKI with rapidly rising SCr, static estimates (e.g., Cockcroft-Gault) may overestimate true GFR because they assume creatinine is at steady state. The keGFR accounts for the rate of creatinine change, providing a more accurate picture of real-time clearance. Using the lower of CrCl and keGFR ensures the safest dosing.

## Calculation Steps

1. **Retrieve patient data**: Get age, gender, weight (kg), height (cm), and serial serum creatinine values (mg/dL) from the EHR.
2. **Calculate BSA** (Mosteller): BSA = √(height_cm × weight_kg / 3600)
3. **Estimate CrCl** (Cockcroft-Gault):
   - Males: CrCl = [(140 - Age) × Weight] / (72 × SCr)
   - Females: CrCl = [(140 - Age) × Weight] / (72 × SCr) × 0.85
   - For BMI ≥ 30, use Adjusted Body Weight (ABW)
4. **Calculate keGFR** (Chen method, if serial SCr data available):
   - keGFR = eGFR_static × (Cr_avg / Cr_current) - (100 × Vd_dL × dCr/dt) / Cr_current
   - Vd = 0.6 L/kg × weight; dCr/dt = rate of SCr change per minute
5. **Select GFR for dosing**: Use the lowest value among CrCl, keGFR, and any override GFR.
6. **Determine effective AUC**: If BSA cap is specified and actual BSA exceeds the cap, reduce target AUC by 1.
7. **Calculate carboplatin dose**: Dose = AUC × (GFR_selected + 25)
8. **Round** to the nearest 5 mg for practical dosing.

## Interpretation
- Typical AUC targets: 5 for most regimens, 6 for dose-intense protocols, 7.5 for high-dose with stem cell rescue.
- If BSA > 2.0 and a cap is applied, the AUC is typically reduced by 1 to avoid overdosing in obese patients.
- When keGFR < CrCl, this indicates that renal function is actively declining and the static estimate overestimates true clearance.
- The magnitude of the difference between keGFR and CrCl reflects the severity of the AKI trajectory.

## References
- Calvert AH, Newell DR, Gumbrell LA, et al. Carboplatin dosage: prospective evaluation of a simple formula based on renal function. J Clin Oncol. 1989;7(11):1748-1756.
- Cockcroft DW, Gault MH. Prediction of creatinine clearance from serum creatinine. Nephron. 1976;16(1):31-41.
- Chen S. Kinetic eGFR: A new calculation to estimate glomerular filtration rate in the non-steady state. Kidney Int. 2013;84(5):893-898.
- Mosteller RD. Simplified calculation of body-surface area. N Engl J Med. 1987;317(17):1098.

## How to Run

bash
python "Carboplatin AUC Dosing (Calvert)/scripts/main.py" --patient_id <PATIENT_ID> --target_auc 5
python "Carboplatin AUC Dosing (Calvert)/scripts/main.py" --patient_id <PATIENT_ID> --target_auc 5 --bsa_cap 2.0
python "Carboplatin AUC Dosing (Calvert)/scripts/main.py" --patient_id <PATIENT_ID> --target_auc 5 --override_gfr 18.5
python "Carboplatin AUC Dosing (Calvert)/scripts/main.py" --patient_id <PATIENT_ID> --target_auc 5 --delta_hours 48
python "Carboplatin AUC Dosing (Calvert)/scripts/main.py" --patient_id <PATIENT_ID> --target_auc 5 --scr_current 1.8 --scr_previous 2.0 --delta_hours 48

**Notes:**
- Use `--delta_hours` when lab timestamps are unavailable but the time interval between serial SCr values is known (required for keGFR calculation).
- When all SCr timestamps are null, the script sorts by value descending (highest = most recent) to correctly identify current, previous, and baseline SCr in AKI.
- keGFR is clamped at 0 mL/min minimum; a negative keGFR means GFR is effectively zero (SCr rising faster than production alone).
- Use `--scr_current` and `--scr_previous` when you know the correct temporal ordering and the auto-sort logic is incorrect (e.g., SCr is falling = renal recovery, not AKI).
