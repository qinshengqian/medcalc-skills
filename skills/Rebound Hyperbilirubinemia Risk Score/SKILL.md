---
name: Rebound Hyperbilirubinemia Risk Score
description: Estimates the risk of rebound hyperbilirubinemia after inpatient phototherapy in neonates ≥35 weeks gestational age.
inputs:
  - name: gestational_age_weeks
    type: integer
    description: Gestational age in completed weeks (must be ≥35)
  - name: age_at_phototherapy_start_hours
    type: integer
    description: Age in hours at the time phototherapy was initiated
  - name: tsb_at_initiation_mg_dL
    type: float
    description: Total serum bilirubin (TSB) in mg/dL at the time phototherapy was initiated
outputs:
  - name: risk_category
    type: string
    description: Risk category for rebound hyperbilirubinemia (Low or Higher)
  - name: risk_rationale
    type: string
    description: Explanation of why the risk category was assigned
---

# Rebound Hyperbilirubinemia Risk Score

## Description
The Rebound Hyperbilirubinemia Risk Score estimates the risk of rebound hyperbilirubinemia after inpatient phototherapy in neonates ≥35 weeks gestational age. It uses three key clinical variables: gestational age, age at phototherapy initiation, and total serum bilirubin (TSB) at the time phototherapy was started.

## Clinical Use Case
This score is used when considering discontinuation of inpatient phototherapy for neonatal jaundice. It helps clinicians decide whether the risk of bilirubin rebounding to treatment threshold levels after stopping phototherapy is acceptably low, or whether continued treatment or closer follow-up is warranted. It should only be applied to neonates ≥35 weeks GA treated with their first episode of inpatient phototherapy.

## Calculation Steps
1. **Determine gestational age category**: <38 weeks or ≥38 weeks
2. **For GA ≥38 weeks**:
   - **Low risk** if TSB at initiation <13 mg/dL AND age at phototherapy start ≥36 hours
   - **Higher risk** if TSB ≥13 mg/dL OR age at start <36 hours
3. **For GA <38 weeks**:
   - **Low risk** if TSB at initiation <15 mg/dL AND age at phototherapy start ≥72 hours
   - **Higher risk** if TSB ≥15 mg/dL OR age at start <72 hours

## Interpretation
- **Low risk**: The probability of rebound hyperbilirubinemia requiring re-initiation of phototherapy is low (<4%). Discontinuation of phototherapy and discharge planning may proceed with appropriate outpatient follow-up.
- **Higher risk**: There is a greater probability of rebound hyperbilirubinemia (>4%). Consider continuing phototherapy longer, or if discontinued, ensure close follow-up with a repeat TSB check within 4-6 hours after stopping and again at 24-48 hours post-discharge.

## How to Run
bash
python "Rebound Hyperbilirubinemia Risk Score/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Chang PW, Kuzniewicz MW, McCulloch CE, Newman TB. A Clinical Prediction Rule for Rebound Hyperbilirubinemia Following Inpatient Phototherapy. Pediatrics. 2017;139(3):e20162896.
- Maisels MJ, et al. A rebound hyperbilirubinemia prediction rule. J Pediatr. 2020.
- MD Calc: https://www.mdcalc.com/calc/10397/rebound-hyperbilirubinemia-risk-score