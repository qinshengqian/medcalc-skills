---
name: PSI/PORT Pneumonia Severity Index
description: Calculates the PSI/PORT score to assess severity and mortality risk in community-acquired pneumonia, guiding site-of-care decisions.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier for EHR data lookup
outputs:
  - name: psi_score
    type: integer
    description: Total PSI/PORT score
  - name: risk_class
    type: string
    description: Risk class (I-V) based on total score
  - name: mortality_rate
    type: string
    description: Estimated mortality rate for the risk class
  - name: recommendation
    type: string
    description: Site-of-care recommendation (outpatient, observation, inpatient, ICU)
---

# PSI/PORT Pneumonia Severity Index

## Description
The Pneumonia Severity Index (PSI), also known as the PORT score, is a clinical prediction rule used to calculate the probability of morbidity and mortality among patients with community-acquired pneumonia. It helps guide site-of-care treatment decisions.

## Clinical Use Case
Used for adult patients diagnosed with community-acquired pneumonia to determine the appropriate level of care (outpatient vs. inpatient vs. ICU) and estimate mortality risk.

## Calculation Steps

### Step 1: Class I Screening
If patient is <50 years old, has no comorbidities (neoplastic disease, liver disease, CHF, cerebrovascular disease, renal disease), and no abnormal vital signs or lab findings, they are automatically Class I.

### Step 2: Point Scoring (if not Class I)

**Demographics:**
- Age (male): +age in years
- Age (female): +age - 10
- Nursing home resident: +10

**Comorbidities:**
- Neoplastic disease: +30
- Liver disease: +20
- Congestive heart failure: +10
- Cerebrovascular disease: +10
- Renal disease: +10

**Physical Examination:**
- Altered mental status: +20
- Respiratory rate ≥30/min: +20
- Systolic blood pressure <90 mmHg: +20
- Temperature <35°C or ≥40°C: +15
- Heart rate ≥125/min: +10

**Laboratory/Radiographic Findings:**
- Arterial pH <7.35: +30
- BUN ≥30 mg/dL: +20
- Sodium <130 mEq/L: +20
- Glucose ≥250 mg/dL: +10
- Hematocrit <30%: +10
- PaO2 <60 mmHg: +10
- Pleural effusion on CXR: +10

### Step 3: Risk Stratification
- Class I: <50 years, no comorbidities, normal vitals/labs → Outpatient
- Class II: ≤70 points → Outpatient
- Class III: 71-90 points → Observation (short-stay inpatient)
- Class IV: 91-130 points → Inpatient
- Class V: >130 points → ICU

## Interpretation
- Class I-II: Low risk, consider outpatient management
- Class III: Moderate risk, consider observation or short hospital stay
- Class IV: High risk, requires hospitalization
- Class V: Very high risk, consider ICU-level care

Mortality estimates:
- Class I: 0.1%
- Class II: 0.6%
- Class III: 0.9%
- Class IV: 9.3%
- Class V: 27.0%

## How to Run
bash
python PSI-PORT/scripts/main.py --patient_id <PATIENT_ID>


## References
- Fine MJ, et al. A prediction rule to identify low-risk patients with community-acquired pneumonia. N Engl J Med. 1997;336(4):243-250.
- ATS/IDSA Guidelines for CAP management.