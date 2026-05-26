---
name: H2FPEF Score for Heart Failure with Preserved Ejection Fraction
description: Estimates the probability of underlying heart failure with preserved ejection fraction (HFpEF) in patients with unexplained dyspnea and preserved LVEF.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: h2fpef_score
    type: integer
    description: Total H2FPEF score (0-9)
  - name: probability
    type: string
    description: Likelihood of HFpEF based on score (low/intermediate/high)
  - name: bmi
    type: float
    description: Calculated BMI from vital signs
---

# H2FPEF Score for Heart Failure with Preserved Ejection Fraction

## Description
The H2FPEF score is a validated diagnostic tool that estimates the probability of heart failure with preserved ejection fraction (HFpEF) in patients presenting with unexplained dyspnea who have preserved left ventricular ejection fraction on echocardiography.

## Clinical Use Case
Use this score in patients with:
- Unexplained dyspnea or exertional intolerance
- Preserved ejection fraction (LVEF ≥50%)
- Need to differentiate HFpEF from non-cardiac causes of dyspnea

## Calculation Steps
The H2FPEF score assigns points based on 6 clinical variables:

| Variable | Criterion | Points |
|----------|-----------|--------|
| **H**eavy (BMI) | BMI ≥30 kg/m² | 2 |
| | BMI 25–29.9 kg/m² | 1 |
| | BMI <25 kg/m² | 0 |
| **2** (≥2 antihypertensives) | Use of ≥2 antihypertensive medications | 1 |
| | Use of <2 antihypertensive medications | 0 |
| **F**ibrillation (Atrial) | Atrial fibrillation present | 1 |
| | No atrial fibrillation | 0 |
| **P**ulmonary artery systolic pressure | PASP >35 mmHg | 1 |
| | PASP ≤35 mmHg | 0 |
| **E**/e' ratio | E/e' >9 | 1 |
| | E/e' ≤9 | 0 |
| **F**illing pressure (Age) | Age ≥60 years | 1 |
| | Age <60 years | 0 |

**Total Score Range: 0–9**

## Interpretation
| Score | Probability of HFpEF | Interpretation |
|-------|---------------------|---------------|
| 0–1 | Low (<20%) | Consider alternate causes of dyspnea; HFpEF unlikely |
| 2–5 | Intermediate (20–50%) | Additional diagnostic testing recommended (e.g., exercise testing, diastolic stress test) |
| 6–9 | High (>50%) | HFpEF likely; consider empiric treatment for HFpEF |

## Data Sources (EHR Tables)
- **patient_information**: birth_date (for age calculation)
- **examination_report**: patient_age, E/e' ratio, PASP (from echocardiography reports)
- **vital_signs**: height, weight (for BMI calculation)
- **diagnostic_record**: atrial fibrillation diagnosis
- **order_inpatient**: antihypertensive medication orders

## How to Run
bash
python "H2FPEF Score for Heart Failure with Preserved Ejection Fraction/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Reddy YNV, et al. A Simple, Evidence-Based Approach to Help Diagnose Heart Failure With Preserved Ejection Fraction. Circulation. 2018;138(8):861-870. doi:10.1161/CIRCULATIONAHA.118.035711
- Reddy YNV, et al. Diagnosis of Heart Failure With Preserved Ejection Fraction: A Scientific Statement From the American Heart Association. JACC. 2022.