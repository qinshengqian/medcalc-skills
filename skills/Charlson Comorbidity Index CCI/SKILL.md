---
name: Charlson Comorbidity Index (CCI)
description: Predicts 10-year mortality in patients with comorbid conditions using weighted comorbidities and age adjustment
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
outputs:
  - name: comorbidity_score
    type: integer
    description: The CCI comorbidity score (without age adjustment)
  - name: age_score
    type: integer
    description: The age-adjusted points added
  - name: total_score
    type: integer
    description: The total CCI score including age adjustment
  - name: ten_year_mortality
    type: float
    description: Estimated 10-year mortality probability
---

# Charlson Comorbidity Index (CCI)

## Description
The Charlson Comorbidity Index (CCI) is a validated tool that predicts 10-year mortality for patients with multiple comorbid conditions. It assigns weighted scores to 17 comorbid conditions and adds age-based points to calculate a total score.

## Clinical Use Case
Used in preoperative assessment and clinical research to quantify overall comorbidity burden and estimate mortality risk. Useful for risk stratification before surgery and for framing the overall disease severity of a patient.

## Calculation Steps
1. Retrieve all diagnoses for the patient from diagnostic_record table
2. Map diagnoses to CCI comorbidity categories using:
   - **Primary method**: ICD-10 code prefix matching against predefined code ranges
   - **Fallback method**: Diagnosis name keyword matching when ICD-10 codes are unavailable (null)
3. Assign weighted scores for each comorbidity:
   - 1 point: Myocardial infarction, Congestive heart failure, Peripheral vascular disease, Cerebrovascular disease, Dementia, Chronic pulmonary disease, Connective tissue disease, Peptic ulcer disease, Mild liver disease, Diabetes without complications
   - 2 points: Hemiplegia, Moderate to severe renal disease, Diabetes with end-organ damage, Any tumor, Leukemia, Lymphoma
   - 3 points: Moderate to severe liver disease
   - 6 points: Metastatic solid tumor, AIDS
4. Calculate age score: Age <50=0, 50-59=1, 60-69=2, 70-79=3, ≥80=4
5. Total CCI = Comorbidity score + Age score
6. Calculate 10-year mortality using the formula: 1 - 0.983^((e^(0.9 * total_score)))
   - Note: At high total scores (≥7), the formula may saturate near 100%, which reflects the very high mortality risk in this group

## Interpretation
- CCI 0: Low comorbidity burden
- CCI 1-2: Mild comorbidity burden
- CCI 3-4: Moderate comorbidity burden
- CCI ≥5: High comorbidity burden

## References
Charlson ME, Pompei P, Ales KL, MacKenzie CR. A new method of classifying prognostic comorbidity in longitudinal studies: development and validation. J Chronic Dis. 1987;40(5):373-383.

## How to Run
bash
python "Charlson Comorbidity Index CCI/scripts/main.py" --patient_id <PATIENT_ID>
