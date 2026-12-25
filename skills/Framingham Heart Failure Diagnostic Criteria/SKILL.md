---
name: Framingham Heart Failure Diagnostic Criteria
description: Diagnoses heart failure based on major and minor clinical criteria from the Framingham Heart Study. A diagnosis of heart failure requires either 2 major criteria OR 1 major criterion plus 2 minor criteria.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: framingham_diagnosis
    type: string
    description: Whether the patient meets Framingham criteria for heart failure (Positive/Negative)
  - name: major_criteria_present
    type: integer
    description: Number of major criteria met
  - name: minor_criteria_present
    type: integer
    description: Number of minor criteria met
  - name: major_criteria_details
    type: string
    description: List of major criteria that are present
  - name: minor_criteria_details
    type: string
    description: List of minor criteria that are present
---

# Framingham Heart Failure Diagnostic Criteria

## Description
The Framingham Heart Failure Diagnostic Criteria are a validated clinical scoring system derived from the Framingham Heart Study used to diagnose congestive heart failure. The criteria are 97% sensitive and 78% specific for identifying patients with definite congestive heart failure.

## Clinical Use Case
This calculator is used when a clinician suspects heart failure in a patient and needs a structured, evidence-based framework to confirm or rule out the diagnosis. It is particularly useful in patients with preserved ejection fraction (HFpEF) where the diagnosis may be less straightforward than in reduced EF heart failure.

## Calculation Steps

### Major Criteria (2+ required for positive diagnosis, or 1 plus 2 minor)
1. Acute pulmonary edema
2. Cardiomegaly
3. Hepatojugular reflux
4. Neck vein distention (jugular venous distension)
5. Paroxysmal nocturnal dyspnea or orthopnea
6. Pulmonary rales
7. Third heart sound (S3 gallop rhythm)
8. Weight loss >4.5 kg in 5 days in response to treatment

### Minor Criteria (2+ required for positive diagnosis, or 2 major)
1. Ankle edema
2. Dyspnea on exertion
3. Hepatomegaly
4. Nocturnal cough
5. Pleural effusion
6. Tachycardia (HR >120 bpm)

**Important:** Minor criteria should ONLY be counted if they cannot be explained by another comorbidity (e.g., dyspnea on exertion secondary to COPD).

### Diagnostic Rule
- Heart failure is diagnosed if: **2 major criteria** are present, OR **1 major criterion + 2 minor criteria** are present
- Otherwise, the criteria for heart failure are NOT met

## Interpretation
- **Positive**: The patient meets Framingham criteria for heart failure — proceed with heart failure management and consider cardiology referral
- **Negative**: The patient does not meet Framingham criteria — consider alternative diagnoses or additional workup if clinical suspicion remains high

## How to Run
Execute the following command:
bash
python "Framingham Heart Failure Diagnostic Criteria/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. McKee PA, Castelli WP, McNamara PM, Kannel WB. The natural history of congestive heart failure: the Framingham study. N Engl J Med. 1971;285(26):1441-1446.
2. Ho KK, Pinsky JL, Kannel WB, Levy D. The epidemiology of heart failure: the Framingham Study. J Am Coll Cardiol. 1993;22(4 Suppl A):6A-13A.
3. Kannel WB, D'Agostino RB, Silbershatz H, et al. Profile for estimating risk of heart failure. Arch Intern Med. 1999;159(11):1197-1204.