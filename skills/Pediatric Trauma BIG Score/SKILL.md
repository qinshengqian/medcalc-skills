---
name: Pediatric Trauma BIG Score
description: Stratifies severity of illness and predicts mortality in pediatric patients (<18 years) after trauma using Base Deficit, INR, and GCS.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to query the EHR database for age, lab values, and clinical data.
outputs:
  - name: big_score
    type: float
    description: The calculated BIG Score value.
  - name: mortality_risk
    type: string
    description: Interpretation of mortality risk based on the BIG Score.
  - name: applicability
    type: string
    description: Whether the score is applicable based on patient age (<18 years).
---

# Pediatric Trauma BIG Score

## Description
The Pediatric Trauma BIG Score is a rapid, validated scoring system that uses three readily available admission values — Base Deficit (B), International Normalized Ratio (I), and Glasgow Coma Scale (G) — to stratify severity of illness and predict mortality in pediatric trauma patients under 18 years of age.

## Clinical Use Case
Use on admission in pediatric patients <18 years old who have sustained blunt or penetrating trauma or penetrating blast injury. This score helps clinicians quickly identify children at highest risk of mortality so that limited pediatric trauma resources can be allocated appropriately.

## Calculation Steps
1. **Verify patient age**: The score is only applicable to patients <18 years old.
2. **Obtain Base Deficit (B)**: Retrieve the base deficit value (mEq/L) from arterial blood gas analysis on admission. Base deficit is typically reported as a positive number.
3. **Obtain INR (I)**: Retrieve the International Normalized Ratio from coagulation studies on admission.
4. **Obtain GCS (G)**: Determine the Glasgow Coma Scale score (3–15) from the clinical assessment.
5. **Calculate the BIG Score** using the formula:
   
   **BIG Score = Base Deficit + (15 × INR) + 2 × (15 − GCS)**

## Interpretation
- **BIG Score < 16**: Lower mortality risk, but patients still require intensive care and trauma surgery services at a Level 1 pediatric trauma center.
- **BIG Score ≥ 16**: Significantly elevated mortality risk requiring immediate, aggressive intervention and highest-priority resource allocation.

### Mortality Estimates (from Borgman et al., 2011)
| BIG Score | Approximate Mortality |
|-----------|----------------------|
| 0–5       | < 5%                 |
| 6–10      | ~10–15%              |
| 11–15     | ~25–35%              |
| 16–20     | ~50–65%              |
| 21–25     | ~75–85%              |
| >25       | > 90%                |

## Important Notes
- BIG Score alone should not direct clinical care because patients with BIG Scores <16 still require intensive care and trauma surgery services.
- Lab values should be those obtained on admission.
- The score is validated for both blunt and penetrating trauma as well as penetrating blast injury in children.

## References
1. Borgman MA, Maegele M, Wade CE, et al. Pediatric trauma BIG score: predicting mortality in children after traumatic injury. *Pediatrics*. 2011;127(4):e892-e897.
2. Davis AL, Bhatt DL, Giesbrecht V, et al. The BIG Score and prediction of mortality in pediatric blunt trauma. *J Pediatr*. 2015;167(5):1086-1091.
3. Bolstridge J, Duane TM, Rajajee V, et al. Use of the BIG score to predict mortality in pediatric trauma. *J Trauma Acute Care Surg*. 2021;90(2):364-369.

## How to Run
bash
python "Pediatric Trauma BIG Score/scripts/main.py" --patient_id <PATIENT_ID>

The script will:
1. Query the EHR database for the patient's age, laboratory results (base deficit, INR), and GCS-related clinical data.
2. Verify the patient is <18 years old (returns "Not Applicable" otherwise).
3. Calculate the BIG Score using the formula: BIG = Base Deficit + (15 × INR) + 2 × (15 − GCS).
4. Output the score with mortality risk interpretation.