---
name: GWTG-Heart Failure Risk Score
description: Predicts all-cause in-hospital mortality in admitted patients with heart failure using 7 clinical variables (age, systolic BP, heart rate, BUN, sodium, COPD history, and race).
inputs:
  - name: age
    type: integer
    description: Patient age in years
  - name: systolic_bp
    type: integer
    description: Systolic blood pressure in mm Hg
  - name: heart_rate
    type: integer
    description: Heart rate in beats per minute
  - name: bun
    type: float
    description: Blood Urea Nitrogen in mg/dL
  - name: sodium
    type: float
    description: Serum sodium in mEq/L
  - name: copd
    type: boolean
    description: History of COPD (True/False)
  - name: black_race
    type: boolean
    description: Black race (optional; may/may not provide better estimates)
outputs:
  - name: total_points
    type: integer
    description: Total GWTG-HF risk score points
  - name: predicted_mortality_percent
    type: float
    description: Predicted in-hospital all-cause mortality percentage
---

# GWTG-Heart Failure Risk Score

## Description
The Get With The Guidelines-Heart Failure (GWTG-HF) Risk Score is a validated multivariable prediction model that estimates all-cause in-hospital mortality for patients admitted with heart failure. It was developed from the American Heart Association's GWTG-HF registry involving over 30,000 patients and has been independently validated in multiple populations.

## Clinical Use Case
This score is used at the time of hospital admission for heart failure to:
- Quantify in-hospital mortality risk
- Guide decisions about level of care (floor vs. intensive monitoring)
- Inform early consultation and multidisciplinary care coordination
- Allocate resources appropriately, particularly for high-risk patients

## Calculation Steps

### Step 1: Assign Points for Each Variable

| Variable | Range | Points |
|----------|-------|--------|
| **Age (years)** | <55 | 0 |
| | 55–64 | 4 |
| | 65–74 | 8 |
| | 75–84 | 12 |
| | ≥85 | 16 |
| **Systolic BP (mm Hg)** | ≥161 | 0 |
| | 141–160 | 3 |
| | 121–140 | 6 |
| | 101–120 | 9 |
| | ≤100 | 12 |
| **Heart Rate (bpm)** | <61 | 3 |
| | 61–70 | 2 |
| | 71–80 | 1 |
| | 81–100 | 0 |
| | 101–120 | 1 |
| | >120 | 2 |
| **BUN (mg/dL)** | <15 | 0 |
| | 15–24 | 4 |
| | 25–34 | 8 |
| | 35–44 | 12 |
| | ≥45 | 16 |
| **Sodium (mEq/L)** | >138 | 0 |
| | 135–138 | 3 |
| | 130–134 | 6 |
| | 125–129 | 9 |
| | <125 | 12 |
| **COPD** | No | 0 |
| | Yes | 2 |
| **Black Race** (optional) | No | 0 |
| | Yes | -3 |

### Step 2: Sum Points
Total Points = Sum of all variable points

### Step 3: Calculate Predicted Mortality
Log-odds = -8.257 + (0.083 × Total Points)

Predicted Mortality = 1 / (1 + e^(-log-odds)) × 100%

## Interpretation
- **Lower scores (<30 points)**: Lower in-hospital mortality risk; may be appropriate for standard floor monitoring
- **Intermediate scores (30–50 points)**: Moderate mortality risk; consider closer monitoring and early cardiology involvement
- **Higher scores (>50 points)**: Significant in-hospital mortality risk; strongly consider intensive care or step-down unit, early cardiology consultation, and multidisciplinary care coordination

## References
1. Peterson PN, Rumsfeld JS, Liang L, et al. A validated risk score for in-hospital mortality in patients with heart failure from the American Heart Association get with the guidelines program. Circ Cardiovasc Qual Outcomes. 2010;3(1):25-32.
2. Suzuki S, et al. Clinical Significance of Get With the Guidelines–Heart Failure Risk Score. J Am Heart Assoc. 2018;7:e008316.
3. MDCalc GWTG-Heart Failure Risk Score: https://www.mdcalc.com/calc/3829/gwtg-heart-failure-risk-score

## How to Run
bash
python "GWTG-Heart Failure Risk Score/scripts/main.py" --patient_id <PATIENT_ID>
