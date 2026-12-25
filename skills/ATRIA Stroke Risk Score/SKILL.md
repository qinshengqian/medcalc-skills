---
name: ATRIA Stroke Risk Score
description: Estimates annual stroke risk in patients with nonvalvular atrial fibrillation, incorporating kidney function (eGFR/proteinuria) and traditional risk factors.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: atria_score
    type: integer
    description: Total ATRIA Stroke Risk Score
  - name: risk_category
    type: string
    description: Risk category (Low/Intermediate/High) based on total score
---

# ATRIA Stroke Risk Score

## Description
The ATRIA (Anticoagulation and Risk Factors in Atrial Fibrillation) Stroke Risk Score estimates the annual risk of ischemic stroke in patients with atrial fibrillation. Unlike CHA₂DS₂-VASc, it incorporates renal function (eGFR and proteinuria), making it particularly useful for patients with significant kidney disease.

## Clinical Use Case
Use this score to quantify stroke risk in patients with nonvalvular atrial fibrillation, especially when renal impairment or proteinuria are important considerations. It serves as an alternative or complement to CHA₂DS₂-VASc for shared decision-making about anticoagulation.

## Calculation Steps

### Step 1: Determine Age Points
Age points differ based on prior stroke history:

**No prior stroke:**
- Age <65: 0 points
- Age 65–74: 1 point
- Age 75–84: 2 points
- Age ≥85: 3 points

**Prior stroke:**
- Age <65: 5 points
- Age 65–74: 6 points
- Age 75–84: 7 points
- Age ≥85: 8 points

### Step 2: Add Comorbidity Points (+1 each)
- Female sex: +1
- Diabetes mellitus: +1
- Congestive heart failure: +1
- Hypertension: +1
- Proteinuria: +1
- eGFR <45 mL/min/1.73 m² or end-stage renal disease: +1

### Step 3: Sum All Points

### Step 4: Determine Risk Category
- Score 0–5: **Low** risk (<1% annual stroke risk)
- Score 6: **Intermediate** risk (~1–2% annual stroke risk)
- Score ≥7: **High** risk (>2% annual stroke risk)

## Data Sources (EHR Tables)
- `patient_information`: Gender, birth_date (for age calculation)
- `diagnostic_record`: Stroke/TIA history, diabetes, CHF, hypertension, proteinuria diagnoses
- `examination_report`: Medical history narratives, patient_age
- `laboratory_result`: eGFR, creatinine, urine albumin-to-creatinine ratio

## Interpretation
- Low risk (0–5): Consider clinical context; aspirin may be reasonable but OAC generally not indicated solely by score.
- Intermediate risk (6): Shared decision-making recommended; OAC generally favored.
- High risk (≥7): OAC strongly recommended unless contraindicated.

## References
- Singer DE, et al. A New Risk Scheme to Predict Ischemic Stroke and Other Thromboembolism in Atrial Fibrillation: The ATRIA Study Stroke Risk Score. J Am Heart Assoc. 2013;2(3):e000250.
- MDCalc: ATRIA Stroke Risk Score (https://www.mdcalc.com/calc/1842/atria-stroke-risk-score)

## How to Run
bash
python "ATRIA Stroke Risk Score/scripts/main.py" --patient_id <PATIENT_ID>
