---
name: Dialysis Duration Needed for Ethylene Glycol Ingestion
description: Estimate the duration of hemodialysis required to reduce toxic alcohol (ethylene glycol or methanol) concentration to a safe level (≤5 mmol/L) in cases of toxic alcohol ingestion.
inputs:
  - name: total_body_water
    type: float
    description: Total body water in liters (estimated via Watson formula or clinical assessment)
  - name: initial_toxic_alcohol_concentration
    type: float
    description: Initial toxic alcohol (ethylene glycol or methanol) concentration in mmol/L
  - name: dialyzer_urea_clearance
    type: float
    description: Dialyzer urea clearance in mL/min at the observed blood flow rate. Defaults to 250 mL/min (standard IHD at Qb ~350 mL/min, Qd ~500 mL/min) if not found in EHR order data.
outputs:
  - name: dialysis_duration_hours
    type: float
    description: Estimated hemodialysis duration in hours needed to achieve toxic alcohol concentration ≤5 mmol/L
---

# Dialysis Duration Needed for Ethylene Glycol (and Methanol) Ingestion

## Description
This calculator estimates the duration of hemodialysis (in hours) required to reduce toxic alcohol concentration to a safe level (≤5 mmol/L) in patients with ethylene glycol or methanol ingestion. It uses the validated Hirsch pharmacokinetic formula based on total body water, initial toxin concentration, and dialyzer clearance. The formula applies equally to both toxic alcohols.

## Clinical Use Case
Used when a patient has ingested ethylene glycol or methanol and requires extracorporeal removal via hemodialysis or CRRT. Helps clinicians determine how long dialysis must continue to adequately clear the toxin, guiding resource planning and treatment decisions.

## Calculation Steps
1. Obtain the patient's total body water (V) in liters — estimated using the Watson formula or clinical assessment.
2. Obtain the initial toxic alcohol concentration (A) in mmol/L from toxicology lab results (ethylene glycol or methanol). If the lab reports in mg/dL, convert using the appropriate molecular weight (EG: 62.07 g/mol; Methanol: 32.04 g/mol).
3. Obtain the dialyzer urea clearance in mL/min at the observed blood flow rate. If not available from the dialysis prescription, a standard default of **250 mL/min** is used (typical for IHD at Qb ~350 mL/min, Qd ~500 mL/min).
4. Calculate k = 80% of dialyzer urea clearance (k = 0.8 × dialyzer urea clearance).
5. Apply the formula: **Dialysis Duration (hours) = [-V × ln(5/A)] / (0.06 × k)**
   - Where 5 mmol/L is the target safe concentration
   - 0.06 is a unit conversion factor
   - V = total body water (L)
   - A = initial toxic alcohol concentration (mmol/L)
   - k = 80% of dialyzer urea clearance (mL/min)

## Interpretation
- The result represents the estimated number of hours of hemodialysis needed to bring toxic alcohol concentration down to ≤5 mmol/L.
- A longer duration indicates a higher initial toxin load, larger volume of distribution, or lower dialyzer efficiency.
- Clinical judgment should still guide the decision to stop dialysis; repeat toxic alcohol levels should be checked to confirm adequate clearance.
- If endogenous metabolism is impaired (e.g., fomepizole or ethanol blocking), the formula remains valid as it accounts primarily for dialytic clearance.

## How to Run
bash
python Dialysis Duration Needed for Ethylene Glycol Ingestion/scripts/main.py --patient_id <PATIENT_ID>


## References
1. Hirsch DJ, Jindal KK, Wong P, Fraser AD. A simple method to estimate the required dialysis time for cases of alcohol poisoning. Kidney International 2001, 60(5): 2021-4.
2. Youssef GM, Hirsch DJ. Validation of a method to predict required dialysis time for cases of methanol and ethylene glycol poisoning. American Journal of Kidney Diseases 2005.
3. McMurray M, Carty D, Toffelmire EB. Predicting methanol clearance during hemodialysis when direct measurement is not available. CANNT Journal 2002, 12(1): 29-38.