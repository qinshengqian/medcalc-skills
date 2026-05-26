---
name: AIMS65 Score for Upper GI Bleeding Mortality
description: Predicts inpatient mortality risk in patients with upper GI bleeding using albumin, INR, mental status, systolic BP, and age.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to query the EHR database
outputs:
  - name: aims65_score
    type: integer
    description: Total AIMS65 score (0-5), where higher scores indicate greater inpatient mortality risk
  - name: mortality_risk
    type: string
    description: Risk category based on the score (low, intermediate, high)
---

# AIMS65 Score for Upper GI Bleeding Mortality

## Description
The AIMS65 score is a validated clinical prediction rule for estimating inpatient mortality in patients presenting with upper gastrointestinal bleeding. It uses five readily available clinical variables at the time of admission.

## Clinical Use Case
Use this score for any patient admitted with upper GI bleeding to estimate their risk of inpatient mortality and help determine the appropriate level of care (e.g., floor bed vs. ICU monitoring).

## Calculation Steps
The AIMS65 score is calculated by summing 1 point for each of the following criteria that are met:

| Component | Criterion | Points |
|-----------|-----------|--------|
| **A**lbumin | < 3.0 g/dL | 1 |
| **I**NR | > 1.5 | 1 |
| **M**ental status | Altered (not alert and oriented) | 1 |
| **S**ystolic BP | ≤ 90 mmHg | 1 |
| **6**5 years | Age > 65 | 1 |

Total score ranges from 0 to 5.

## Interpretation

| Score | Mortality Risk | Risk Category |
|-------|---------------|---------------|
| 0 | ~0.3% | Low |
| 1 | ~0.8% | Low-Intermediate |
| 2 | ~1.6% | Intermediate |
| 3 | ~3.7% | High-Intermediate |
| 4 | ~8% | High |
| 5 | ~12% | Very High |

A score ≥ 2 warrants consideration of closer monitoring (e.g., step-down or ICU level care) and early endoscopic intervention.

## How to Run
bash
python AIMS65\ Score\ for\ Upper\ GI\ Bleeding\ Mortality/scripts/main.py --patient_id <PATIENT_ID>


## References
- Saltzman JR, Tabak YP, Hyett BH, Sun X, Travis AC, Johannes RS. A simple risk score accurately predicts in-hospital mortality, length of stay, and cost in acute upper GI bleeding. Gastrointest Endosc. 2011;74(6):1215-1224.
- Hyett BH, Abougergi MS, Travis AC, Saltzman JR. AIMS65 compared with Glasgow-Blatchford, Rockall, and other risk scores for upper GI bleeding: A systematic review and meta-analysis. Gastrointest Endosc. 2022;95(4):726-737.