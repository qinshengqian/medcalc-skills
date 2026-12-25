---
name: G8 Geriatric Screening Tool
description: Geriatric screening tool to identify elderly cancer patients who need comprehensive geriatric assessment (CGA)
inputs:
  - name: patient_id
    type: string
    description: Patient identifier to retrieve clinical data from EHR
outputs:
  - name: g8_score
    type: integer
    description: Total G8 score (0-17), with ≤14 indicating need for CGA
  - name: interpretation
    type: string
    description: Clinical interpretation and recommendations
---

# G8 Geriatric Screening Tool

## Description
The G8 (Geriatric 8) is a validated screening tool designed to identify elderly cancer patients who would benefit from a Comprehensive Geriatric Assessment (CGA). It consists of 8 items derived from the Mini Nutritional Assessment (MNA) questionnaire plus age, with a total score ranging from 0 to 17 points.

## Clinical Use Case
- Screening tool for patients aged ≥70 years with cancer
- Quick assessment (3-5 minutes) to identify vulnerable patients
- Determines need for comprehensive geriatric assessment
- Helps guide treatment decisions in oncology
- Predicts treatment toxicity, functional decline, and survival

## Calculation Steps

### G8 Items and Scoring:

| Item | Question | Scoring |
|------|----------|----------|
| **1. Age** | Patient's age in years | >85: 0 points<br>80-85: 1 point<br><80: 2 points |
| **2. Food Intake** | Has food intake declined in past 3 months? | Severe decrease: 0 points<br>Moderate decrease: 1 point<br>No decrease: 2 points |
| **3. Weight Loss** | Weight loss in last 3 months | >3 kg: 0 points<br>1-3 kg: 1 point<br>No weight loss: 2 points |
| **4. Mobility** | Current mobility status | Bed/chair bound: 0 points<br>Gets out of bed but doesn't go out: 1 point<br>Goes out: 2 points |
| **5. Neuropsychological** | Current neuropsychological problems | Severe dementia/depression: 0 points<br>Mild dementia: 1 point<br>No problems: 2 points |
| **6. BMI** | Body mass index (kg/m²) | <19: 0 points<br>19 to <21: 1 point<br>21 to <23: 2 points<br>≥23: 3 points |
| **7. Polypharmacy** | Takes >3 prescription drugs/day? | Yes: 0 points<br>No: 1 point |
| **8. Self-assessed Health** | Health status vs. peers | Not as good: 0 points<br>Does not know: 1 point<br>As good: 2 points<br>Better: 3 points |

### Total Score: 0-17 points (higher = better health status)

## Interpretation

| Score | Interpretation | Recommendation |
|-------|---------------|----------------|
| **≤14** | ABNORMAL - Vulnerable | Proceed with Comprehensive Geriatric Assessment (CGA) |
| **>14** | NORMAL - Fit | May proceed with planned oncologic treatment, monitor for emerging frailty |

### CGA Components for Score ≤14:
- Functional assessment (ADL/IADL)
- Cognitive screening (Mini-Cog, MoCA)
- Depression screening (GDS-15)
- Comprehensive medication review
- Nutritional assessment
- Fall risk evaluation (Timed Get Up and Go)
- Comorbidity review (CIRS-G)
- Chemotherapy toxicity estimation (CARG, CRASH)

## References
1. Bellera CA, et al. Screening older cancer patients: first evaluation of the G-8 geriatric screening tool. Ann Oncol. 2012;23(8):2166-2172.
2. Bellera C, et al. Screening for vulnerability in older cancer patients: the ONCODAGE Prospective Multicenter Cohort Study. PLoS One. 2014;9(12):e115060.
3. ASCO Guidelines on Geriatric Assessment in Older Adults With Cancer. JCO. 2018.

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>


### Example:
bash
python scripts/main.py --patient_id P011_9ebfb77e


### Output:
Returns JSON with G8 score, item breakdown, interpretation, and clinical recommendations.