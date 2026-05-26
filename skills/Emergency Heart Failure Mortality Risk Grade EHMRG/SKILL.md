---
name: Emergency Heart Failure Mortality Risk Grade (EHMRG)
description: Estimates 7-day mortality of emergency heart failure patients using the EHMRG score
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR database
outputs:
  - name: ehmrg_score
    type: integer
    description: Total EHMRG point score
  - name: risk_grade
    type: string
    description: Risk grade A through E
  - name: mortality_7d
    type: string
    description: Estimated 7-day mortality risk percentage
---

# Emergency Heart Failure Mortality Risk Grade (EHMRG)

## Description
The Emergency Heart Failure Mortality Risk Grade (EHMRG) is a validated clinical prediction rule that estimates the risk of death within 7 days of emergency department presentation for patients with acute heart failure. It was developed by Dr. Douglas Lee and colleagues in Ontario, Canada.

## Clinical Use Case
This score is used in the emergency department setting to risk-stratify patients presenting with acute decompensated heart failure. It helps clinicians decide on disposition (admission vs. discharge) and the intensity of monitoring and treatment required. **This score is not intended for use in dialysis-dependent patients.**

## Calculation Steps
The EHMRG score is calculated by summing points from the following variables:

| Variable | Condition | Points |
|---|---|---|
| Age | (not scored directly in the simplified version) | — |
| Transported by EMS | Yes | +60 |
| Systolic BP (max 160 mmHg) | <90 mmHg | +95 |
| | 90–109 mmHg | +35 |
| | 110–160 mmHg | 0 |
| Heart Rate (min 80, max 120 bpm) | >110 bpm | +25 |
| | 80–110 bpm | 0 |
| Oxygen Saturation (max 92%) | ≤85% | +55 |
| | 86–89% | +30 |
| | 90–92% | +10 |
| | >92% | 0 |
| Creatinine (mg/dL) | >2.0 | +55 |
| | 1.7–2.0 | +30 |
| | 1.5–1.6 | +20 |
| | ≤1.4 | 0 |
| Potassium (mmol/L) | ≤3.9 | +5 |
| | 4.0–4.5 | 0 |
| | ≥4.6 | +30 |
| Troponin > ULN | Yes | +60 |
| Active Cancer | Yes | +45 |
| Metolazone use at home | Yes | +60 |

### Risk Grade Classification

| Score Range | Risk Grade | 7-Day Mortality |
|---|---|---|
| <80 | A | 0.4% |
| 80–99 | B | 1.8% |
| 100–119 | C | 6.5% |
| 120–139 | D | 15.2% |
| ≥140 | E | 33.2% |

## Interpretation
- **Grade A (low risk):** May be considered for discharge with outpatient follow-up
- **Grade B (low-moderate risk):** Consider observation unit or expedited outpatient workup
- **Grade C (moderate risk):** Admission recommended for diuresis and monitoring
- **Grade D (high risk):** Admission with close monitoring and aggressive hemodynamic optimization
- **Grade E (very high risk):** High-intensity admission, consider ICU-level care, aggressive treatment of decompensation

## How to Run
bash
python "Emergency Heart Failure Mortality Risk Grade EHMRG/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Lee DS, et al. Prospective Validation of the Emergency Heart Failure Mortality Risk Grade (EHMRG). Circulation. 2019.
- Lee DS, et al. Validation of the EHMRG for 7-day and 30-day mortality. CIRCULATIONAHA. 2018.
- MDCalc: https://www.mdcalc.com/calc/1755/emergency-heart-failure-mortality-risk-grade-ehmrg