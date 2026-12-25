---
name: Gupta Postoperative Pneumonia Risk
description: Predicts risk of postoperative pneumonia using the Gupta NSQIP-based risk calculator
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: total_points
    type: integer
    description: Total Gupta Postoperative Pneumonia Risk score
  - name: risk_category
    type: string
    description: Risk category (Low/Moderate/High) with estimated percentage
---

# Gupta Postoperative Pneumonia Risk

## Description
The Gupta Postoperative Pneumonia Risk calculator predicts the risk of developing pneumonia after surgery. It was developed and validated using the American College of Surgeons National Surgical Quality Improvement Program (NSQIP) database by Gupta et al. (2013).

## Clinical Use Case
This calculator is used preoperatively to identify patients at elevated risk for postoperative pneumonia. It helps guide:
- Surgical decision-making and informed consent
- Intensity of perioperative monitoring
- Prophylactic respiratory care strategies
- ICU admission planning
- Duration of hospital stay anticipation

## Calculation Steps
The score is calculated by summing points from 7 independent predictors:

### 1. Age (years)
- <40: 0 points
- 40-59: 1 point
- 60-69: 2 points
- 70-79: 3 points
- ≥80: 4 points

### 2. COPD
- No: 0 points
- Yes (causing functional disability, hospitalization, or FEV1 <75%): 2 points

### 3. Functional Status
- Independent: 0 points
- Partially dependent: 2 points
- Totally dependent: 3 points

### 4. ASA Class
- 1: 0 points
- 2: 1 point
- 3: 3 points
- 4 or 5: 4 points

### 5. Preoperative Sepsis
- None: 0 points
- SIRS: 2 points
- Sepsis: 4 points
- Septic shock: 6 points

### 6. Smoking within Last Year
- No: 0 points
- Yes: 1 point

### 7. Procedure Type
- Other: 0 points
- Major abdominal: 3 points
- Non-cardiac thoracic: 4 points
- Aortic repair: 4 points

### Risk Stratification by Total Points
| Points | Risk Category | Estimated Risk |
|--------|--------------|----------------|
| <3 | Low | ~1.0% |
| 3 | Low | ~1.7% |
| 4 | Moderate | ~2.6% |
| 5 | Moderate | ~4.3% |
| 6 | Moderate | ~6.9% |
| 7 | High | ~10.8% |
| 8 | High | ~16.5% |
| 9 | High | ~24.3% |
| ≥10 | High | ~33.8% |

## Interpretation
- **Low risk (<3 points):** Routine postoperative monitoring; standard pulmonary hygiene measures.
- **Moderate risk (4-6 points):** Enhanced prophylactic measures; closer monitoring; consider incentive spirometry, early mobilization, and aggressive pulmonary toilet.
- **High risk (≥7 points):** Consider briefer procedures where possible; enhanced prophylactic measures; close monitoring; possibly extend hospital stay or ICU monitoring; low threshold for respiratory concern.

## Data Extraction from EHR
The following data points are extracted from the EHR database:
- **Age**: `visit_inpatient.patient_age`
- **COPD**: `diagnostic_record` or `admission_record.past_medical_history`
- **Functional status**: Inferred from `admission_record.physical_examination` and clinical notes
- **ASA class**: `anethesia_record.asa_class_code`
- **Sepsis**: `admission_record.past_medical_history` or clinical notes
- **Smoking**: `diagnostic_record` or `admission_record.personal_history`
- **Procedure type**: `anethesia_record.propose_surgery_name` or `anethesia_record.intraoperative_surgical_name`

## How to Run
bash
python "Gupta Postoperative Pneumonia Risk/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Gupta H, Gupta PK, Fang X, et al. Development and validation of a risk calculator for postoperative pneumonia. Mayo Clin Proc. 2013;88(11):1241-1249. doi:10.1016/j.mayocp.2013.07.016
- MDCalc: Gupta Postoperative Pneumonia Risk - https://www.mdcalc.com/calc/10199/gupta-postoperative-pneumonia-risk