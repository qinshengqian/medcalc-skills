---
name: Dialysis Duration Needed for Methanol Ingestion
description: Estimate the duration of hemodialysis required to reduce methanol concentration to a safe level (≤5 mmol/L) in cases of toxic alcohol ingestion.
inputs:
  - name: total_body_water
    type: float
    description: Total body water in liters (estimated via Watson formula or clinical assessment)
  - name: initial_methanol_concentration
    type: float
    description: Initial methanol concentration in mmol/L
  - name: dialyzer_urea_clearance
    type: float
    description: Dialyzer urea clearance in mL/min at the observed blood flow rate
outputs:
  - name: dialysis_duration_hours
    type: float
    description: Estimated hemodialysis duration in hours needed to achieve methanol concentration ≤5 mmol/L
---

# Dialysis Duration Needed for Methanol Ingestion

## Description
This calculator estimates the duration of hemodialysis (in hours) required to reduce methanol concentration to a safe level (≤5 mmol/L) in patients with methanol poisoning. It uses a validated pharmacokinetic formula based on total body water, initial toxin concentration, and dialyzer clearance.

## Clinical Use Case
Used when a patient has ingested methanol and requires extracorporeal removal via hemodialysis or CRRT. Helps clinicians determine how long dialysis must continue to adequately clear the toxin, guiding resource planning and treatment decisions. Particularly important in patients with AKI (as in combined ethylene glycol/methanol ingestion) where endogenous clearance is impaired.

## Calculation Steps
1. Obtain the patient's total body water (V) in liters — estimated using the Watson formula or clinical assessment.
   - **Watson formula (males):** TBW = 2.447 − 0.09156 × age + 0.1074 × height(cm) + 0.3362 × weight(kg)
   - **Watson formula (females):** TBW = −2.097 + 0.1069 × height(cm) + 0.2466 × weight(kg)
   - **Simplified estimate:** TBW ≈ 0.6 × weight(kg) for males, 0.5 × weight(kg) for females
2. Obtain the initial methanol concentration (A) in mmol/L:
   - **Preferred:** Direct toxicology lab result (methanol level)
   - **Fallback:** If no direct methanol level is available, estimate from the osmolar gap:
     - Calculate expected osmolality = 2 × [Na] + [Glucose]/18 + [BUN]/2.8 (+ [Ethanol] × 0.217 if ethanol present)
     - Osmolar gap = Measured osmolality − Calculated osmolality
     - Estimated methanol ≈ osmolar gap (1 mmol/L methanol ≈ 1 mOsm/kg)
3. Obtain the dialyzer urea clearance in mL/min at the observed blood flow rate (typical range 250–300 mL/min for standard HD).
4. Calculate k = 80% of dialyzer urea clearance (k = 0.8 × dialyzer urea clearance) to account for the ratio of methanol clearance to urea clearance.
5. Apply the formula: **Dialysis Duration (hours) = [−V × ln(5/A)] / (0.06 × k)**
   - Where 5 mmol/L is the target safe concentration
   - 0.06 is a unit conversion factor (converts mL/min to L/hour: 0.06 = 60/1000)
   - V = total body water (L)
   - A = initial methanol concentration (mmol/L)
   - k = 80% of dialyzer urea clearance (mL/min)

## Interpretation
- The result represents the estimated number of hours of hemodialysis needed to bring methanol concentration down to ≤5 mmol/L.
- A longer duration indicates a higher initial toxin load, larger volume of distribution, or lower dialyzer efficiency.
- Clinical judgment should still guide the decision to stop dialysis; repeat methanol levels should be checked to confirm adequate clearance.
- If endogenous metabolism is impaired (e.g., fomepizole or ethanol blocking ADH), the formula remains valid as it accounts primarily for dialytic clearance.
- For mixed ingestions (methanol + ethylene glycol), calculate dialysis duration separately for each toxin and use the longer duration.
- Some guidelines recommend a lower target of ≤3 mmol/L; if so, substitute 3 for 5 in the formula.

## How to Run
bash
# Standard intermittent hemodialysis (default dialyzer urea clearance = 250 mL/min)
python "Dialysis Duration Needed for Methanol Ingestion/scripts/main.py" --patient_id <PATIENT_ID>

# CRRT (override clearance to match effluent rate, e.g., 2.4 L/h = 40 mL/min)
python "Dialysis Duration Needed for Methanol Ingestion/scripts/main.py" --patient_id <PATIENT_ID> --clearance 40

# Override total body water if clinically indicated
python "Dialysis Duration Needed for Methanol Ingestion/scripts/main.py" --patient_id <PATIENT_ID> --clearance 40 --tbw 50


## CRRT Considerations
- CRRT clearance ≈ effluent rate (L/h × 1000 / 60 = mL/min), which is far lower than standard HD (250–300 mL/min)
- Expected CRRT durations are substantially longer (often 2–3 days vs. 8–12 hours for HD)
- Monitor methanol levels every 4–6 hours during CRRT
- If hemodynamics improve, consider transitioning to intermittent HD to accelerate clearance
- Continue fomepizole throughout CRRT with q4h dosing (per dialysis supplement protocol)
- Do not discontinue CRRT until methanol ≤5 mmol/L, anion gap normalizes, AND symptoms resolve
- Watch for rebound methanol levels after discontinuation

## References
1. Hirsch DJ, Jindal KK, Wong P, Fraser AD. A simple method to estimate the required dialysis time for cases of alcohol poisoning. Kidney International 2001, 60(5): 2021-4.
2. Youssef GM, Hirsch DJ. Validation of a method to predict required dialysis time for cases of methanol and ethylene glycol poisoning. American Journal of Kidney Diseases 2005.
3. McMurray M, Carty D, Toffelmire EB. Predicting methanol clearance during hemodialysis when direct measurement is not available. CANNT Journal 2002, 12(1): 29-38.