---
name: Fracture Risk for Women with Known Bone Mineral Density (BMD)
description: Estimates 5-year vertebral, non-vertebral, and hip fracture risk for postmenopausal women using clinical risk factors and BMD T-score (Black et al. 2001 Fracture Index with known BMD).
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: total_points
    type: integer
    description: Total risk score based on the Fracture Index with known BMD
  - name: fracture_risk_5yr
    type: string
    description: Estimated 5-year fracture risk category (Low <5%, Moderate 5-10%, High >10%)
  - name: risk_category
    type: string
    description: Risk stratification category (Low, Moderate, High)
---

# Fracture Risk for Women with Known Bone Mineral Density (BMD)

## Description
The Fracture Index with known Bone Mineral Density (BMD) estimates 5-year vertebral, non-vertebral, and hip fracture risk for female patients with historical and radiographic information surrounding their bone health. This clinical decision tool was derived by Black et al. (2001) through an assessment of 7782 women who were followed as a cohort for many years.

## Clinical Use Case
This calculator is used for postmenopausal women who have already undergone DXA scanning and have a known BMD T-score. It integrates clinical risk factors with bone density measurements to provide a more precise fracture risk estimate than either factor alone. It is particularly useful when counseling patients about the need for pharmacologic intervention versus lifestyle measures alone.

## Calculation Steps

### Variable Scoring

1. **Patient Age**
   - < 65 years = 0 points
   - 65-69 years = 1 point
   - 70-74 years = 2 points
   - 75-79 years = 3 points
   - 80-84 years = 4 points
   - ≥ 85 years = 5 points

2. **Bone Mineral Density (T-score)**
   - ≥ -1.0 = 0 points
   - ≥ -2.0 up to but not including -1.0 = 2 points
   - ≥ -2.5 up to but not including -2.0 = 3 points
   - ≤ -2.5 = 4 points

3. **Prior fracture after age 50** (Yes = +1, No = 0)

4. **Mother had hip fracture after age 50** (Yes = +1, No = 0)

5. **Body weight < 125 lbs (56.6 kg)** (Yes = +1, No = 0)

6. **Active smoker** (Yes = +1, No = 0)

7. **Requires arm assistance to stand from chair** (Yes = +2, No = 0)

### Total Score Interpretation (5-Year Fracture Risk)
- Score < 3: Low risk (< 5%)
- Score 3-5: Moderate risk (5-10%)
- Score > 5: High risk (> 10%)

## Data Sources (EHR)
- **patient_information**: Gender, birth_date (for age calculation)
- **vital_signs**: Weight (kg)
- **examination_report**: DXA T-score (femoral neck), medical history (smoking, functional status, fracture history, family history)
- **diagnostic_record**: Fracture diagnoses, osteoporosis/osteopenia status

## How to Run
bash
python "Fracture Risk for Women with Known Bone Mineral Density (BMD)/scripts/main.py" --patient_id <PATIENT_ID>


## References
Black DM, Steinbuch M, Palermo L, et al. An assessment tool for predicting fracture risk in postmenopausal women. Osteoporos Int. 2001;12(7):519-28.