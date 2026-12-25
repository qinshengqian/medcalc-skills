---
name: Obstetric Comorbidity Index
description: Determines the risk of severity of maternal morbidity by summarizing the burden of maternal comorbidities into a single score.
inputs:
  - name: patient_id
    type: string
    description: The unique identifier for the patient in the EHR database.
outputs:
  - name: obcmi_score
    type: integer
    description: The Obstetric Comorbidity Index score (0-21), where higher scores indicate greater risk of severe maternal morbidity.
---

# Obstetric Comorbidity Index

## Description
The Obstetric Comorbidity Index (OB-CMI) is a validated clinical tool that prospectively identifies women at risk of severe maternal morbidity at the time of delivery. It summarizes the burden of maternal comorbidities into a single number and integrates multiple compounding comorbidities to highlight the cumulative risk associated with a patient's conditions.

## Clinical Use Case
This index is used during delivery planning to:
- Systematically account for how comorbidities might affect maternal morbidity risk
- Determine how intensively a patient needs to be monitored
- Assess whether a lower threshold for intervention during labor is warranted
- Identify at-risk women whose condition warrants increased surveillance and targeted care

## Calculation Steps
The OB-CMI assigns 1 point for each of the following conditions present (maximum 21 points):

1. **Preeclampsia with severe features or eclampsia** - Identified from diagnostic_record (ICD-10: O14.1, O14.2, O15.x)
2. **Preeclampsia, gestational or chronic hypertension** - Identified from diagnostic_record (ICD-10: O11.x, O13.x, O14.0, I10-I13.x, R03.0 does NOT qualify)
3. **Congestive heart failure** - Identified from diagnostic_record (ICD-10: I50.x)
4. **Pulmonary hypertension** - Identified from diagnostic_record (ICD-10: I27.x)
5. **Ischemic heart disease or cardiac arrhythmia** - Identified from diagnostic_record (ICD-10: I20-I25, I44-I49)
6. **Congenital heart and/or valvular disease** - Identified from diagnostic_record (ICD-10: Q20-Q28, I05-I09, I34-I39)
7. **Multiple gestation** - Identified from diagnostic_record or examination_report (ICD-10: O30.x)
8. **Fetal death** - Identified from diagnostic_record (ICD-10: O36.4, Z37.1-Z37.4)
9. **Placenta previa, accreta spectrum, or abruption** - Identified from diagnostic_record (ICD-10: O43.x, O44.x, O45.x)
10. **Previous cesarean delivery or myomectomy** - Identified from diagnostic_record (ICD-10: O34.2x, Z98.891)
11. **Autoimmune disease or lupus** - Identified from diagnostic_record (ICD-10: M05, M06, M32-M35, M45, L10)
12. **HIV/AIDS** - Identified from diagnostic_record (ICD-10: B20-B24)
13. **Sickle cell disease, bleeding disorder, coagulopathy, or anticoagulation** - Identified from diagnostic_record (ICD-10: D55-D58, D65-D69, Z79.01)
14. **Epilepsy, cerebrovascular accident, or neuromuscular disorder** - Identified from diagnostic_record (ICD-10: G40-G41, I60-I69, G70-G73)
15. **Chronic renal disease** - Identified from diagnostic_record (ICD-10: N18.x)
16. **Asthma** - Identified from diagnostic_record (ICD-10: J45.x)
17. **Diabetes mellitus with insulin therapy** - Identified from diagnostic_record (ICD-10: O24.0, O24.3, E10.x, E11.x with insulin use)
18. **Maternal age ≥ 40 years** - Derived from patient_information.birth_date or examination_report.patient_age
19. **Substance use disorder** - Identified from diagnostic_record (ICD-10: F10-F19, excluding F10.x0 for alcohol abuse)
20. **Alcohol abuse** - Identified from diagnostic_record (ICD-10: F10.x0)
21. **BMI ≥ 30 kg/m²** - Derived from vital_signs.height and vital_signs.weight; from examination_report.medical_history (BMI text extraction); or from diagnostic_record (ICD-10: E66.x, Z68.3x, Z68.4x)

**Important Note**: Elevated blood pressure reading (R03.0) without a diagnosis of hypertension does NOT qualify for the hypertension comorbidity point.

## Interpretation
| Score | Risk Category | Interpretation |
|-------|--------------|---------------|
| 0 | Low | Standard risk; routine monitoring appropriate |
| 1-2 | Low-Moderate | Slightly elevated risk; consider enhanced awareness |
| 3-4 | Moderate | Moderate risk; consider increased surveillance and lower threshold for intervention |
| 5+ | High | Significant risk; recommend intensive monitoring and proactive intervention planning |

A score of 4 indicates moderate risk, warranting increased surveillance during labor and a lower threshold for intervention, particularly in the context of TOLAC.

## References
- Bateman BT, et al. Development of a comorbidity index for use in obstetric patients. Obstet Gynecol. 2013;122(3):549-557.
- Easter SR, Bateman BT, Sweeney VH, et al. A comorbidity-based screening tool to predict severe maternal morbidity at the time of delivery. Am J Obstet Gynecol. 2019;221(3):271.e1-271.e10.

## How to Run

python "Obstetric Comorbidity Index/scripts/main.py" --patient_id <PATIENT_ID>
