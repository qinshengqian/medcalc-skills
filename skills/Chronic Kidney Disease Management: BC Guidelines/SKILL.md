---
name: Chronic Kidney Disease Management: BC Guidelines
description: Primary care management of chronic kidney disease based on BC Guidelines, providing monitoring frequency, blood pressure targets, renoprotective therapy recommendations, and referral indications.
inputs:
  - name: sex
    type: string
    description: Patient sex (Male/Female)
  - name: age
    type: integer
    description: Patient age in years
  - name: eGFR
    type: float
    description: Estimated glomerular filtration rate in mL/min/1.73 m2
  - name: UACR
    type: float
    description: Urine albumin-to-creatinine ratio in mg/g
  - name: has_diabetes
    type: boolean
    description: Whether the patient has diabetes mellitus
outputs:
  - name: ckd_stage
    type: string
    description: CKD stage classification
  - name: albuminuria_category
    type: string
    description: Albuminuria category (A1/A2/A3)
  - name: monitoring_frequency
    type: string
    description: Recommended monitoring frequency
  - name: bp_target
    type: string
    description: Blood pressure target
  - name: raas_blocker_indicated
    type: boolean
    description: Whether RAAS blockade is indicated
  - name: sglt2i_indicated
    type: boolean
    description: Whether SGLT2 inhibitor is indicated
  - name: statin_indicated
    type: boolean
    description: Whether statin therapy is indicated
  - name: referral_indicated
    type: boolean
    description: Whether nephrology referral is indicated
  - name: referral_reasons
    type: string
    description: Reasons for nephrology referral
---

# Chronic Kidney Disease Management: BC Guidelines

## Description
This tool simplifies the BC Chronic Kidney Disease guidelines for primary care management. It provides patient-specific outputs including CKD staging, monitoring frequency, blood pressure targets, renoprotective therapy indications, and referral criteria.

## Clinical Use Case
Use this calculator for adult patients with known or suspected CKD to guide management decisions in primary care, including how often to monitor, what blood pressure targets to aim for, which renoprotective therapies to consider, and when to refer to nephrology.

## Calculation Steps
1. **CKD Staging**: Classify CKD stage based on eGFR (G1-G5) and albuminuria category (A1-A3) using KDIGO heat map
2. **Monitoring Frequency**: Determine follow-up interval based on eGFR and albuminuria risk category
3. **Blood Pressure Target**: Assign BP target based on diabetes status and albuminuria level
4. **RAAS Blockade**: Indicate if ACEi/ARB is recommended (diabetes with albuminuria, or UACR >= 30 mg/g)
5. **SGLT2 Inhibitor**: Indicate if SGLT2i is recommended (diabetes with eGFR >= 20, or albuminuria with eGFR >= 20)
6. **Statin Therapy**: Indicate if statin is recommended (age >= 50 with CKD, or high cardiovascular risk)
7. **Referral Criteria**: Determine if nephrology referral is indicated based on eGFR, albuminuria, and other clinical parameters

## Interpretation
- CKD stages range from G1 (eGFR >=90) to G5 (eGFR <15)
- Albuminuria categories: A1 (<30 mg/g), A2 (30-299 mg/g), A3 (≥300 mg/g)
- Higher stages and albuminuria categories indicate greater risk for progression and complications
- Referral is indicated for eGFR <30, persistent ACR >30 mg/mmol, rapid eGFR decline, refractory hypertension, or persistent hyperkalemia

## References
- BC Guidelines: Chronic Kidney Disease – Diagnosis and Management (October 2019)
- KDIGO 2012 Clinical Practice Guideline for the Evaluation and Management of CKD
- KDIGO 2024 Clinical Practice Guideline for the Evaluation and Management of CKD

## How to Run
bash
python "Chronic Kidney Disease Management: BC Guidelines/scripts/main.py" --patient_id <PATIENT_ID>
