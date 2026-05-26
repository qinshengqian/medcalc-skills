---
name: Preoperative Mortality Predictor (PMP) Score
description: Predicts risk of perioperative mortality in general surgery patients using 16 objective preoperative variables.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: pmp_score
    type: float
    description: The total PMP Score used to estimate perioperative mortality risk
  - name: risk_category
    type: string
    description: Qualitative risk category based on the PMP Score
---

# Preoperative Mortality Predictor (PMP) Score

## Description
The Preoperative Mortality Predictor (PMP) Score is a validated tool that predicts the risk of perioperative mortality in general surgery patients. It uses 16 objective preoperative variables that are readily available at the bedside, making it simple and practical for clinical use.

## Clinical Use Case
This calculator is used during preoperative assessment to estimate a patient's risk of death during the perioperative period. It is particularly useful for:
- Shared decision-making discussions with patients and families
- Determining the appropriate level of postoperative monitoring (e.g., ICU, step-down unit)
- Informing informed consent discussions
- Quality benchmarking across surgical programs

## Calculation Steps
The PMP Score is calculated by summing points from 16 preoperative variables:

| Variable | Points |
|---|---|
| Inpatient (vs. outpatient) | +6 |
| Sepsis | +4 |
| Poor functional status (total assistance for all ADLs) | +3 |
| Disseminated cancer | +1 |
| Age < 65 | 0 |
| Age 65-69 | +0.5 |
| Age 70-79 | +1 |
| Age ≥ 80 | +2 |
| Cardiac comorbidity (dyspnea + CHF, past MI/angina, PAD, hypertension requiring medication) | +5 |
| Pulmonary comorbidity (ventilator, COPD history, current pneumonia) | +3 |
| Renal comorbidity (dialysis, renal failure) | +1 |
| Liver comorbidity (ascites, esophageal varices) | +1 |
| Steroids for chronic condition | +1 |
| Weight loss >10% in last 6 months | +1 |
| Bleeding disorder | +1 |
| DNR status | +1 |
| Obesity | -1 |

## Interpretation
Higher scores indicate greater perioperative mortality risk. The score provides an objective, evidence-based estimate to guide clinical decision-making, resource allocation, and patient counseling.

## References
- Vaid S, Bell T, Grimm R, et al. Predicting risk of death in general surgery patients on the basis of preoperative variables using American College of Surgeons National Surgical Quality Improvement Program data. Perm J. 2012;16(4):10-17.
- MDcalc: Preoperative Mortality Predictor (PMP) Score. https://www.mdcalc.com/calc/10097/preoperative-mortality-predictor-pmp-score

## How to Run
Execute the script with the patient ID as a command-line argument:
bash
python "Preoperative Mortality Predictor (PMP) Score/scripts/main.py" --patient_id <PATIENT_ID>
