---
name: TIMI Risk Score for STEMI
description: Estimates 30-day mortality in patients with ST-elevation myocardial infarction (STEMI)
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: timi_score
    type: integer
    description: Total TIMI Risk Score for STEMI (0-13)
  - name: mortality_risk_30day
    type: string
    description: Estimated 30-day all-cause mortality risk percentage
---

# TIMI Risk Score for STEMI

## Description
The TIMI Risk Score for STEMI is a validated clinical scoring system that estimates 30-day all-cause mortality risk in patients presenting with ST-elevation myocardial infarction. It was derived from the InTIME II trial and published by Morrow et al. (2000).

## Clinical Use Case
This score should be calculated for all patients diagnosed with acute STEMI at the time of initial presentation to help:
- Stratify patients by short-term mortality risk
- Guide intensity of monitoring and level of care post-reperfusion
- Inform discussions with patients and families regarding prognosis
- Assist in clinical decision-making regarding aggressiveness of interventions

## Calculation Steps
The TIMI Risk Score for STEMI assigns points based on 8 clinical variables:

| Variable | Criteria | Points |
|----------|----------|--------|
| Age | < 65 years | 0 |
| | 65–74 years | +2 |
| | ≥ 75 years | +3 |
| Diabetes, Hypertension, or Angina | Any one present | +1 |
| Systolic BP < 100 mmHg | Yes | +3 |
| Heart rate > 100 bpm | Yes | +2 |
| Killip Class II–IV | JVD or any pulmonary exam findings of CHF | +2 |
| Weight < 67 kg | Yes | +1 |
| Anterior ST Elevation or LBBB | Yes | +1 |
| Time to treatment > 4 hours | Yes | +1 |

**Maximum possible score: 14 points**

## Interpretation

| Score | 30-Day Mortality Risk |
|-------|----------------------|
| 0 | 1.1% |
| 1 | 1.6% |
| 2 | 2.2% |
| 3 | 4.4% |
| 4 | 8.2% |
| 5 | 13.7% |
| 6 | 19.2% |
| 7 | 26.8% |
| 8 | 35.9% |
| 9 | 46.7% |
| 10 | 59.6% |
| 11+ | >65% |

- **Low risk** (score 0–3): 30-day mortality ≤4.4%
- **Intermediate risk** (score 4–6): 30-day mortality 8.2–19.2%
- **High risk** (score ≥7): 30-day mortality ≥26.8%

## How to Run
bash
python "TIMI Risk Score for STEMI/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Morrow DA, Antman EM, Charlesworth A, et al. TIMI risk score for ST-elevation myocardial infarction: A convenient, bedside, clinical score for risk assessment at presentation. Circulation. 2000;102(17):2031-2037.
2. Morrow DA, Antman EM, Giugliano RP, et al. Application of the TIMI risk score for STEMI in the National Registry of Myocardial Infarction 3. JAMA. 2001;286(11):1356-1359.
