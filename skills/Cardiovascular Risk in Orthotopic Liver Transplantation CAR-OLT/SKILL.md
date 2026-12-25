---
name: Cardiovascular Risk in Orthotopic Liver Transplantation (CAR-OLT)
description: Predicts cardiovascular risk in orthotopic liver transplantation (OLT) using a point-based scoring system.
inputs:
  - name: sex
    type: string
    description: Patient sex (Men/Women)
  - name: age
    type: integer
    description: Current age in years
  - name: race
    type: string
    description: Race category (White/Black/Others)
  - name: working_status
    type: string
    description: Working status (Working for income/Not working for income)
  - name: education_level
    type: string
    description: Education level (College+/≤ High school/unknown)
  - name: atrial_fibrillation
    type: boolean
    description: Presence of atrial fibrillation
  - name: respiratory_failure_ventilator
    type: boolean
    description: Respiratory failure on ventilator at transplant
  - name: pulmonary_hypertension
    type: boolean
    description: Presence of pulmonary hypertension
  - name: hcc
    type: boolean
    description: Presence of hepatocellular carcinoma
  - name: hypertension
    type: boolean
    description: Presence of treated hypertension
  - name: diabetes
    type: boolean
    description: Presence of treated diabetes
  - name: heart_failure
    type: boolean
    description: Presence of heart failure
outputs:
  - name: car_olt_score
    type: integer
    description: Total CAR-OLT point score
---

# Cardiovascular Risk in Orthotopic Liver Transplantation (CAR-OLT)

## Description
The CAR-OLT score is a point-based prediction model that predicts the 1-year risk for death or hospitalization related to a major cardiovascular disease (CVD) event after orthotopic liver transplantation (OLT). It was developed by VanWagner et al. (2017) using a large national cohort.

## Clinical Use Case
This calculator is used during pre-transplant evaluation to assess cardiovascular risk and guide the need for additional cardiac workup prior to liver transplantation. It helps identify patients who may benefit from formal cardiology evaluation, noninvasive stress imaging, or invasive cardiac testing.

## Calculation Steps
The score is computed by summing points assigned across 12 variables:

| Variable | Category | Points |
|---|---|---|
| **Sex** | Men | 0 |
| | Women | +1 |
| **Age** | <45 | 0 |
| | 45-49 | -6 |
| | 50-54 | -4 |
| | 55-59 | +2 |
| | 60-64 | +5 |
| | ≥65 | +8 |
| **Race** | Others | 0 |
| | White | +7 |
| | Black | +10 |
| **Working status** | Working for income | 0 |
| | Not working for income | +10 |
| **Education level** | College+ | 0 |
| | ≤ High school/unknown | +5 |
| **Atrial fibrillation** | No | 0 |
| | Yes | +25 |
| **Respiratory failure on ventilator** | No | 0 |
| | Yes | +13 |
| **Pulmonary hypertension** | No | 0 |
| | Yes | +9 |
| **HCC** | Yes | 0 |
| | No | +6 |
| **Hypertension** | No | 0 |
| | Yes | +4 |
| **Diabetes** | No | 0 |
| | Yes | +4 |
| **Heart failure** | No | 0 |
| | Yes | +7 |

## Interpretation
- A high score should trigger formal cardiology evaluation and optimization, not automatic transplant exclusion.
- Very-low and low-risk patients may be able to proceed without provocative cardiac testing.
- For higher scores, consider:
  - Cardiology consultation
  - Noninvasive stress imaging ± invasive cardiac testing
  - Closer postoperative monitoring
- Do not rely on this score alone; integrate with comprehensive clinical assessment and multidisciplinary expertise.

## References
- VanWagner LB, et al. A point-based prediction model for cardiovascular risk in orthotopic liver transplantation: the CAR-OLT score. Hepatology. 2017;66:1968-1979.
- VanWagner LB, et al. The cardiovascular risk in orthotopic liver transplantation score. Liver Transpl. 2018;24(4):559-569.

## How to Run
bash
python "Cardiovascular Risk in Orthotopic Liver Transplantation CAR-OLT/scripts/main.py" --patient_id <PATIENT_ID>
