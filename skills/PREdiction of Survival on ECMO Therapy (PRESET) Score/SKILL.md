---
name: PREdiction of Survival on ECMO Therapy (PRESET) Score
description: Predicts survival after ECMO for acute respiratory distress syndrome based on MAP, lactate, pH, platelets, and hospital days pre-ECMO.
inputs:
  - name: mean_arterial_pressure
    type: float
    description: Mean arterial pressure in mmHg
  - name: lactate
    type: float
    description: Lactate concentration in mmol/L
  - name: ph
    type: float
    description: Arterial pH
  - name: platelets
    type: integer
    description: Platelet count in x1000 cells/uL
  - name: hospital_days_pre_ecmo
    type: integer
    description: Number of hospital days before ECMO initiation
outputs:
  - name: preset_score
    type: integer
    description: Total PRESET score (0-15)
  - name: risk_class
    type: string
    description: Risk class (I-IV) based on total score
  - name: icu_mortality
    type: string
    description: Estimated ICU mortality percentage
---

# PREdiction of Survival on ECMO Therapy (PRESET) Score

## Description
The PRESET Score predicts in-hospital survival for adult patients placed on venovenous extracorporeal membrane oxygenation (VV-ECMO) for acute respiratory distress syndrome (ARDS). It uses pre-ECMO extrapulmonary parameters to estimate the probability of ICU survival.

## Clinical Use Case
Use this score when considering ECMO initiation for a patient with severe ARDS to estimate their likelihood of survival and guide shared decision-making with patients, families, and the multidisciplinary team.

## Calculation Steps
1. **Mean Arterial Pressure (mmHg):**
   - >100 → 0 points
   - 91–100 → +1 point
   - 81–90 → +2 points
   - 71–80 → +3 points
   - ≤70 → +4 points

2. **Lactate Concentration (mmol/L):**
   - ≤1.50 → 0 points
   - 1.51–3.00 → +1 point
   - 3.01–6.00 → +2 points
   - 6.01–10.00 → +3 points
   - >10.00 → +4 points

3. **Arterial pH:**
   - >7.300 → 0 points
   - 7.201–7.300 → +1 point
   - 7.101–7.200 → +2 points
   - ≤7.100 → +3 points

4. **Platelet Count (x1000 cells/µL):**
   - >200 → 0 points
   - 101–200 → +1 point
   - ≤100 → +2 points

5. **Hospital Days Pre-ECMO:**
   - ≤2 → 0 points
   - 3–7 → +1 point
   - >7 → +2 points

**Total Score Range:** 0–15

## Interpretation
| Score Range | Risk Class | ICU Mortality |
|-------------|-----------|---------------|
| 0–5         | Class I   | ~26%          |
| 6–8         | Class II  | ~47%          |
| 9–11        | Class III | ~65%          |
| ≥12         | Class IV  | ~82%          |

Patients with a low (≤5) PRESET Score showed a 74% survival rate in the derivation cohort and 86% in the internal validation cohort. Higher scores indicate progressively worse survival probability.

## References
- Hilder M, et al. the PREdiction of Survival on ECMO Therapy-Score (PRESET). Crit Care. 2017;21:301. doi:10.1186/s13054-017-1888-6
- Montero S, et al. The PRESET-Score: the extrapulmonary predictive survival model for extracorporeal membrane oxygenation in severe ARDS. J Intensive Care. 2018;6:34.

## How to Run
bash
python "PREdiction of Survival on ECMO Therapy (PRESET) Score/scripts/main.py" --patient_id <PATIENT_ID>
