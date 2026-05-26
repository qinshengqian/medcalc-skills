---
name: PSI/PORT Score: Pneumonia Severity Index for CAP
description: Calculates the Pneumonia Severity Index (PSI/PORT Score) to assess severity and mortality risk in community-acquired pneumonia (CAP)
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: total_score
    type: integer
    description: The total PSI/PORT score
  - name: risk_class
    type: string
    description: Risk class (I through V)
  - name: mortality_rate
    type: string
    description: Estimated 30-day mortality rate for the risk class
---

# PSI/PORT Score: Pneumonia Severity Index for CAP

## Description
The Pneumonia Severity Index (PSI), also known as the PORT Score, is a clinical prediction rule used to stratify patients with community-acquired pneumonia (CAP) into risk categories for 30-day mortality. It helps guide admission and treatment decisions.

## Clinical Use Case
Used for adult patients presenting with community-acquired pneumonia to:
- Assess disease severity and prognosis
- Guide site-of-care decisions (outpatient, inpatient, ICU)
- Inform discussions with patients and families about expected outcomes

## Calculation Steps

### Step 1: Demographics
- Age: +age in years (male), +age - 10 (female)
- Nursing home resident: +10

### Step 2: Comorbidities
- Neoplastic disease: +30
- Liver disease: +20
- Congestive heart failure: +10
- Cerebrovascular disease: +10
- Renal disease: +10
- Immunocompromised: +10

### Step 3: Physical Examination
- Altered mental status: +20
- Respiratory rate ≥ 30: +20
- Systolic BP < 90 mmHg: +20
- Temperature < 35°C or ≥ 40°C: +15
- Heart rate ≥ 125 bpm: +10

### Step 4: Laboratory and Radiographic Findings
- Arterial pH < 7.35: +30
- BUN ≥ 30 mg/dL: +20
- Sodium < 130 mEq/L: +20
- Glucose ≥ 250 mg/dL: +10
- Hematocrit < 30%: +10
- PaO2 < 60 mmHg or SpO2 < 90%: +10 (checked from lab results; PaO2 checked first, SpO2 used as fallback)
- Pleural effusion on CXR: +10

### Step 5: Risk Classification
| Risk Class | Score | 30-Day Mortality |
|------------|-------|-----------------|
| I | Not applicable (age <50, no comorbidities, normal vitals/labs) | 0.1% |
| II | ≤ 70 | 0.6% |
| III | 71–90 | 2.8% |
| IV | 91–130 | 8.2% |
| V | > 130 | 29.2% |

## Interpretation
- **Class I–II**: Low risk – consider outpatient management
- **Class III**: Moderate risk – brief inpatient observation or outpatient with close follow-up
- **Class IV**: High risk – requires inpatient hospitalization
- **Class V**: Very high risk – consider ICU-level care; high mortality risk

## How to Run

python "PSI-PORT Score: Pneumonia Severity Index for CAP/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Fine MJ, et al. A prediction rule to identify low-risk patients with community-acquired pneumonia. N Engl J Med. 1997;336(4):243-250.
- MDCalc PSI/PORT Score calculator: https://www.mdcalc.com/psi-port-score-pneumonia-severity-index-cap