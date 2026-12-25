---
name: Ranson's Criteria for Pancreatitis Mortality
description: Predicts mortality risk in acute pancreatitis based on admission and 48-hour laboratory and clinical parameters
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR system
outputs:
  - name: ranson_score
    type: integer
    description: Total Ranson score (0-10)
  - name: mortality_rate
    type: string
    description: Estimated mortality rate based on score
  - name: severity
    type: string
    description: Severity classification (mild/moderate/severe)
---

# Ranson's Criteria for Pancreatitis Mortality

## Description
Ranson's criteria is a validated scoring system used to predict the severity and mortality of acute pancreatitis. It uses 5 parameters measured at admission and 6 parameters measured at 48 hours after admission. Originally developed for non-gallstone pancreatitis; a separate set exists for gallstone pancreatitis.

## Clinical Use Case
Used in acute pancreatitis to stratify patients by risk of mortality and to guide level of care (floor vs. ICU). Best applied within the first 48 hours of presentation.

## Calculation Steps

### Non-Gallstone Pancreatitis (used here as default):

**At Admission (5 criteria):**
1. Age > 55 years → 1 point
2. WBC > 16,000/mm³ → 1 point
3. Blood glucose > 200 mg/dL → 1 point
4. Serum LDH > 350 IU/L → 1 point
5. AST (SGOT) > 250 IU/L → 1 point

**At 48 Hours (6 criteria):**
6. Hematocrit decrease > 10 percentage points from admission → 1 point
7. Serum calcium < 8 mg/dL → 1 point
8. PaO2 < 60 mmHg → 1 point
9. Base deficit > 4 mEq/L → 1 point
10. Fluid sequestration > 6 L → 1 point
11. BUN rise > 5 mg/dL from admission → 1 point

### Interpretation:
| Score | Mortality Rate |
|-------|---------------|
| 0-2   | < 1%          |
| 3-4   | ~15%          |
| 5-6   | ~40%          |
| 7-8   | ~100%         |

- Score 0-2: Mild pancreatitis, generally manageable on the floor
- Score 3-5: Moderate to severe, consider ICU monitoring
- Score ≥6: Severe, ICU care required

## How to Run
bash
python "Ranson's Criteria for Pancreatitis Mortality/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Ranson JH, et al. Surg Gynecol Obstet. 1974;139(1):69-81.
- Ranson JH. Surg Clin North Am. 1981;61(1):55-66.
