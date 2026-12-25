---
name: TIMI Risk Score for UA/NSTEMI
description: Estimates 14-day risk of all-cause mortality, new or recurrent MI, or severe recurrent ischemia requiring urgent revascularization in patients with unstable angina and non-ST elevation myocardial infarction.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: timi_score
    type: integer
    description: Total TIMI Risk Score (0-7)
  - name: risk_category
    type: string
    description: Risk category based on score (low: 0-2, intermediate: 3-4, high: 5-7)
  - name: estimated_event_rate
    type: string
    description: Estimated 14-day event rate based on score
---

# TIMI Risk Score for UA/NSTEMI

## Description
The TIMI Risk Score for UA/NSTEMI is a validated prognostic tool that estimates the 14-day risk of the composite endpoint of all-cause mortality, new or recurrent myocardial infarction, or severe recurrent ischemia requiring urgent revascularization in patients presenting with unstable angina or non-ST elevation myocardial infarction.

## Clinical Use Case
This score is used at the time of initial presentation in patients with symptoms suggestive of ACS (unstable angina or NSTEMI) to:
- Stratify patients into low, intermediate, and high-risk categories
- Guide therapeutic decisions (patients with score ≥3 benefit from early invasive strategy)
- Inform intensity of monitoring and care level
- Aid in disposition planning

## Calculation Steps
The TIMI Risk Score is calculated by summing 1 point for each of the following 7 criteria present:

| Criterion | Points |
|-----------|--------|
| Age ≥65 years | +1 |
| ≥3 CAD risk factors (hypertension, hypercholesterolemia, diabetes, family history of CAD, or current smoker) | +1 |
| Known CAD (stenosis ≥50%) | +1 |
| Aspirin use in prior 7 days | +1 |
| Severe angina (≥2 angina episodes in 24 hours) | +1 |
| ST deviation ≥0.5mm on ECG | +1 |
| Elevated cardiac biomarker (troponin or CK-MB) | +1 |

**Total Score: 0-7 points**

## Interpretation

| Score | Risk Category | 14-Day Event Rate |
|-------|---------------|-------------------|
| 0-1 | Low | ~3-5% |
| 2 | Low-Intermediate | ~8% |
| 3 | Intermediate | ~13% |
| 4 | Intermediate-High | ~20% |
| 5 | High | ~26% |
| 6-7 | Very High | ~41% |

- Patients with score ≥3 are considered intermediate-to-high risk and benefit from early invasive management
- A score of 0 does NOT equate to zero risk of adverse outcome
- Newer chest pain risk scores (e.g., HEART Score) may better stratify risk in undifferentiated chest pain patients

## References
- Antman EM, Cohen M, Bernink PJ, et al. The TIMI Risk Score for Unstable Angina/Non–ST Elevation MI: A Method for Prognostication and Therapeutic Decision Making. JAMA. 2000;284(7):835–842.

## How to Run
bash
python TIMI\ Risk\ Score\ for\ UA-NSTEMI/scripts/main.py --patient_id <PATIENT_ID>
