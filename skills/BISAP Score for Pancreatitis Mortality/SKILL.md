---
name: BISAP Score for Pancreatitis Mortality
description: Predicts in-hospital mortality risk in acute pancreatitis using 5 early clinical factors (BUN, Impaired mental status, SIRS, Age, Pleural effusion)
inputs:
  - name: patient_id
    type: string
    description: Patient identifier used to query EHR data
outputs:
  - name: bisap_score
    type: integer
    description: Total BISAP score (0-5)
  - name: mortality_risk
    type: string
    description: Estimated in-hospital mortality risk category
---

# BISAP Score for Pancreatitis Mortality

## Description
The BISAP (Bedside Index for Severity in Acute Pancreatitis) score is a simple, validated clinical prediction rule used to estimate the risk of in-hospital mortality in patients with acute pancreatitis. It uses 5 easily obtainable clinical variables within the first 24 hours of presentation.

## Clinical Use Case
Used for early risk stratification in patients presenting with acute pancreatitis to determine the need for ICU monitoring versus ward-level care. Particularly useful in the emergency department or at the time of admission.

## Calculation Steps
The BISAP score is calculated by assigning 1 point for each of the following 5 criteria:

1. **B - BUN > 25 mg/dL**: Blood urea nitrogen elevation suggests dehydration or renal impairment
2. **I - Impaired mental status (GCS < 15)**: Altered mental status indicates systemic illness severity
3. **S - SIRS (≥2 criteria)**:
   - Temperature > 38°C or < 36°C
   - Heart rate > 90 bpm
   - Respiratory rate > 20/min or PaCO2 < 32 mmHg
   - WBC > 12,000/mm³ or < 4,000/mm³ or > 10% immature bands
4. **A - Age > 60 years**: Advanced age is an independent risk factor
5. **P - Pleural effusion**: Presence of pleural effusion on imaging suggests systemic inflammation

Total score ranges from 0 to 5.

## Interpretation
| BISAP Score | Mortality Risk | Management Recommendation |
|-------------|---------------|--------------------------|
| 0           | ~0.2%         | Low risk; ward-level care likely sufficient |
| 1           | ~0.7%         | Low risk; ward-level care with monitoring |
| 2           | ~2.4%         | Moderate risk; close monitoring, consider step-down unit |
| 3           | ~6.0%         | High risk; ICU or step-down unit recommended |
| 4           | ~13.6%        | Very high risk; ICU admission strongly recommended |
| 5           | ~22.5%        | Extremely high risk; ICU with aggressive support |

## References
- Wu BU, Johannes RS, Sun X, Conwell DL, Banks PA. Early changes in blood urea nitrogen predict mortality in acute pancreatitis. Gastroenterology. 2009;137(1):129-135.
- Wu BU, Johannes RS, Sun X, Tabak Y, Conwell DL, Banks PA. The early prediction of mortality in acute pancreatitis: a large population-based study. Gut. 2008;57(12):1698-1703.

## How to Run
bash
python "BISAP Score for Pancreatitis Mortality/scripts/main.py" --patient_id <PATIENT_ID>
