---
name: Harmless Acute Pancreatitis Score (HAPS)
description: Identifies patients who do not require intensive care for their first episode of acute pancreatitis.
inputs:
  - name: patient_id
    type: string
    description: The unique identifier of the patient in the EHR database
outputs:
  - name: haps_score
    type: integer
    description: The total HAPS score (0-3)
  - name: interpretation
    type: string
    description: Clinical interpretation of the score
---

# Harmless Acute Pancreatitis Score (HAPS)

## Description
The Harmless Acute Pancreatitis Score (HAPS) is a simple clinical scoring system developed to identify patients presenting with their first episode of acute pancreatitis who are likely to have a non-severe, "harmless" course and do not require intensive care.

## Clinical Use Case
HAPS is used at initial presentation of acute pancreatitis to help triage patients. A score of 0 suggests the patient will not develop pancreatic necrosis, require dialysis, artificial ventilation, or suffer a fatal outcome. It is particularly useful for identifying low-risk patients who may be managed on a general medical floor rather than an ICU setting.

## Calculation Steps
The HAPS consists of 3 variables, each scored 0 or 1:

1. **Peritonitis (rebound tenderness/guarding)**
   - Absent = 0 points
   - Present = 1 point

2. **Creatinine ≥ 2 mg/dL (177 µmol/L)**
   - No = 0 points
   - Yes = 1 point

3. **Hematocrit**
   - Male: ≥ 43% = 1 point, < 43% = 0 points
   - Female: ≥ 39.6% = 1 point, < 39.6% = 0 points

**Total Score** = Sum of all three components (range 0-3)

## Interpretation
- **Score of 0**: Non-severe pancreatitis. The patient is likely to have a harmless course without pancreatic necrosis, need for dialysis, artificial ventilation, or fatal outcome.
- **Score ≥ 1**: Not classified as harmless; further risk stratification and closer monitoring may be warranted.

## Important Notes
- The HAPS is designed to identify LOW-risk patients only, not high-risk patients.
- HAPS should not be used in isolation to suggest a patient will have a "harmless" course, but may be an additional useful piece of data in otherwise low-risk patients.
- HAPS applies to patients with their FIRST episode of acute pancreatitis.

## References
- Lankisch PG, Weber-Dany B, Hebel K, et al. The Harmless Acute Pancreatitis Score: A Clinical Algorithm for Rapid Initial Stratification of Nonsevere Disease. Clin Gastroenterol Hepatol. 2009;7(6):702-705.
- Maisonneuve P, Forsmark C, Lankisch P, et al. The harmless acute pancreatitis score (HAPS) identifies non-severe acute pancreatitis. Am J Gastroenterol. 2021.

## How to Run
To calculate the HAPS score for a specific patient, run:

bash
python Harmless\ Acute\ Pancreatitis\ Score\ \(HAPS\)/scripts/main.py --patient_id <PATIENT_ID>


Example:
bash
python Harmless\ Acute\ Pancreatitis\ Score\ \(HAPS\)/scripts/main.py --patient_id P000175_1c565b21
