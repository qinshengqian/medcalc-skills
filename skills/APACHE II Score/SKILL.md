---
name: APACHE II Score
description: Acute Physiology and Chronic Health Evaluation II score for predicting ICU mortality based on physiological parameters, age, and chronic health status
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier
outputs:
  - name: apache_ii_score
    type: integer
    description: Total APACHE II score (0-71)
  - name: mortality_rate
    type: float
    description: Estimated hospital mortality rate (0-1)
---

# APACHE II Score

## Description
The APACHE II (Acute Physiology and Chronic Health Evaluation II) score is a severity-of-disease classification system used in intensive care units. It predicts ICU and hospital mortality based on the worst values of 12 physiological measurements during the first 24 hours of ICU admission, along with age and chronic health status.

## Clinical Use Case
- Risk stratification of ICU patients on admission
- Predicting hospital mortality probability
- Guiding discussions about prognosis with families
- Benchmarking ICU quality of care
- Research and severity adjustment for clinical trials

## Calculation Steps
1. **Acute Physiology Score (APS)**: Sum of scores for 12 variables (worst values in first 24h):
   - Temperature (°C)
   - Mean arterial pressure or systolic BP (mmHg)
   - Heart rate (/min)
   - Respiratory rate (/min)
   - Oxygenation: A-a gradient if FiO2 ≥ 0.5, otherwise PaO2
   - Arterial pH
   - Serum sodium (mEq/L)
   - Serum potassium (mEq/L)
   - Serum creatinine (mg/dL) — doubled if acute kidney injury present
   - Hematocrit (%)
   - White blood cell count (×10³/µL)
   - Glasgow Coma Scale (15 - GCS = score)

2. **Age Score**: 0 (≤44), 2 (45-54), 3 (55-64), 5 (65-74), 6 (≥75)
   Per the original Knaus 1985 APACHE II paper.

3. **Chronic Health Score**: 
   - 0: No severe organ insufficiency or immunocompromise
   - 2: Post-operative (elective surgical) patient with chronic health condition
   - 5: Non-operative or emergency post-operative patient with chronic health condition

4. **Total**: APS + Age Score + Chronic Health Score

## Interpretation
| Score Range | Mortality Rate |
|------------|---------------|
| 0-4        | ~4%           |
| 5-8        | ~8%           |
| 9-12       | ~15%          |
| 13-16      | ~20%          |
| 17-20      | ~25-35%       |
| 21-24      | ~40%          |
| 25-28      | ~50-60%       |
| 29-35      | ~60-80%       |
| >35        | >80%          |

Note: Actual mortality varies by diagnosis category and ICU characteristics.

## Data Limitations & Warnings
- **FiO2**: The script first searches laboratory results for FiO2. If not found, it checks order_inpatient (e.g., mechanical ventilation orders) for FiO2 settings. If still not found, it defaults to 0.21 (room air). When FiO2 ≥ 0.5, the A-a gradient is used for oxygenation scoring; otherwise PaO2 is used. An incorrect FiO2 default may significantly underestimate severity.
- **pH**: The script matches pH lab items including variants like 'pH (arterial)'. If no arterial or venous pH is found in the database, pH score defaults to 0, which may underestimate severity in acidotic/alkalotic patients.
- **GCS**: The script attempts to extract GCS from examination reports, admission records, and vital signs. If not found in the database, it defaults to 15 (normal), which may underestimate severity. A warning is displayed when this occurs.
- **MAP**: If systolic/diastolic blood pressure is not available, MAP score defaults to 0. This may underestimate severity.
- **Creatinine with AKI**: When AKI is diagnosed and creatinine ≥ 1.5 mg/dL, the base creatinine score is doubled per APACHE II guidelines.
- Always verify results against clinical data when warnings are present.

## References
- Knaus WA, Draper EA, Wagner DP, Zimmerman JE. APACHE II: a severity of disease classification system. Crit Care Med. 1985;13(10):818-829.
- Bion JF, Aitchison TC, Edlin SA, Ledingham IM. Sickness scoring and response to treatment as predictors of outcome from critical illness. Intensive Care Med. 1988;14:167-172.

## How to Run
bash
python APACHE\ II\ Score/scripts/main.py --patient_id <PATIENT_ID>
