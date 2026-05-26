---
name: Nutrition Risk in the Critically Ill (NUTRIC) Score
description: Identifies critically ill patients who can benefit from nutrition therapy by assessing nutritional risk based on age, illness severity, comorbidities, hospital days prior to ICU, and IL-6.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: nutric_score
    type: integer
    description: Total NUTRIC Score (0-9 with IL-6, 0-8 without)
  - name: risk_category
    type: string
    description: "Low risk" (score ≤4) or "High risk" (score ≥5)
---

# Nutrition Risk in the Critically Ill (NUTRIC) Score

## Description
The NUTRIC Score is the first nutritional risk assessment tool developed and validated specifically for ICU patients. It identifies critically ill patients who are most likely to benefit from aggressive nutrition therapy. The modified NUTRIC (mNUTRIC) includes IL-6 as an optional parameter.

## Clinical Use Case
Use this score for critically ill patients admitted to the ICU to:
- Determine nutritional risk stratification
- Guide nutrition therapy decisions (aggressive vs. conservative approach)
- Predict 28-day mortality risk associated with nutritional status

## Calculation Steps
The NUTRIC Score is calculated from 6 variables:

1. **Age** (years):
   - <50 → 0 points
   - 50–74 → 1 point
   - ≥75 → 2 points

2. **APACHE II Score**:
   - <15 → 0 points
   - 15–19 → 1 point
   - 20–27 → 2 points
   - ≥28 → 3 points

3. **SOFA Score** (initial, on presentation):
   - <6 → 0 points
   - 6–9 → 1 point
   - ≥10 → 2 points

4. **Number of Comorbidities**:
   - 0–1 → 0 points
   - ≥2 → 1 point

5. **Days in Hospital to ICU Admission**:
   - 0 → 0 points
   - ≥1 → 1 point

6. **IL-6** (pg/mL) — Optional:
   - 0–399 → 0 points
   - ≥400 → 1 point

**Total Score**: Sum of all points (0–9 with IL-6, 0–8 without)

## Interpretation
- **Score ≤4**: Low nutrition risk (~1% 28-day mortality) — Consider standard nutrition approach
- **Score ≥5**: High nutrition risk — Consider aggressive nutrition therapy (enteral or parenteral)

## Data Sources in EHR
- **Age**: `patient_information.birth_date` or `visit_inpatient.patient_age`
- **APACHE II & SOFA Scores**: `admission_record.accessory_examination` (documented in clinical narrative). If not explicitly documented, the calculator will estimate these scores from available vitals (`vital_signs`) and labs (`laboratory_result`).
- **Comorbidities**: `admission_record.past_medical_history` and `diagnostic_record` (chronic conditions)
- **Days in Hospital Prior to ICU**: `admission_record.admission_time` vs. ICU transfer date, or `vital_signs.days_in_hospital`
- **IL-6**: `laboratory_result` where `test_item_name` = 'Interleukin-6'
- **Vital Signs (for estimation)**: `vital_signs` (heart_rate, breathe, temperature, systolic/diastolic_pressure)
- **Labs (for estimation)**: `laboratory_result` (sodium, potassium, creatinine, hematocrit/hemoglobin, WBC, pH, bilirubin, platelets, BUN, glucose)

## How to Run
bash
python "Nutrition Risk in the Critically Ill (NUTRIC) Score/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Heyland DK, et al. Identifying critically ill patients who benefit the most from nutrition therapy: the development and initial validation of a novel risk assessment tool. Crit Care. 2011;15(6):R268.
- Rahman A, et al. Further validation of the "modified NUTRIC" nutritional risk assessment tool. Clin Nutr. 2016;35(1):178-183.
- MDCalc: https://www.mdcalc.com/calc/4011/nutrition-risk-critically-ill-nutric-score
