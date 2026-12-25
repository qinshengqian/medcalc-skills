---
name: RAPID Score for Pleural Infection
description: Predicts mortality in patients with pleural infection using Renal (BUN), Age, Pleural fluid purulence, Infection source, and Dietary (albumin) factors.
inputs:
  - name: bun
    type: float
    description: Blood Urea Nitrogen (BUN) in mg/dL
  - name: age
    type: integer
    description: Patient age in years
  - name: purulent_fluid
    type: boolean
    description: Whether the pleural fluid is purulent (True=purulent, False=non-purulent)
  - name: hospital_acquired
    type: boolean
    description: Whether the infection source is hospital-acquired (True=hospital-acquired, False=community-acquired)
  - name: albumin
    type: float
    description: Serum albumin in g/dL
outputs:
  - name: rapid_score
    type: integer
    description: Total RAPID score (0-7)
  - name: risk_category
    type: string
    description: Risk category (Low/Medium/High)
  - name: mortality_3mo
    type: string
    description: Estimated 3-month mortality
---

# RAPID Score for Pleural Infection

## Description
The RAPID score (Renal, Age, Purulence, Infection source, Dietary) is a validated prognostic tool that predicts mortality in patients with confirmed pleural infection. It stratifies patients into low, medium, and high risk categories based on five clinical and laboratory parameters available at the time of presentation.

## Clinical Use Case
Use in patients with confirmed pleural infection (parapneumonic effusion or empyema) to:
- Estimate mortality risk at 3 months and 12 months
- Guide discussions with patients and families regarding prognosis
- Inform decisions about aggressiveness of intervention

**Important:** This score is designed for pleural INFECTION, not malignant effusions.

## Calculation Steps

### Step 1: BUN (Serum Urea)
- <14 mg/dL (<5 mmol/L) → 0 points
- 14–23 mg/dL (5–8 mmol/L) → +1 point
- >23 mg/dL (>8 mmol/L) → +2 points

### Step 2: Age
- <50 years → 0 points
- 50–70 years → +1 point
- >70 years → +2 points

### Step 3: Purulent Pleural Fluid
- Yes (purulent) → 0 points
- No (non-purulent) → +1 point

### Step 4: Infection Source
- Community-acquired → 0 points
- Hospital-acquired → +1 point

### Step 5: Serum Albumin
- ≥2.7 g/dL (≥27 g/L) → 0 points
- <2.7 g/dL (<27 g/L) → +1 point

### Total Score: Sum of all components (range 0–7)

## Interpretation

| Score Range | Risk Category | 3-Month Mortality | 12-Month Mortality |
|-------------|--------------|-------------------|-------------------|
| 0–2         | Low          | ~1.5%             | ~5%               |
| 3–4         | Medium       | ~10–20%           | ~20–30%           |
| 5–7         | High         | >30%              | >40%              |

## Management Considerations
- Low risk patients may be better candidates for invasive surgical therapy (VATS, thoracotomy)
- Higher risk patients may benefit from earlier aggressive intervention
- Higher risk patients who are sicker at presentation may be better suited for less invasive therapies (tube thoracostomy, fibrinolytics)

## How to Run
bash
python RAPID\ Score\ for\ Pleural\ Infection/scripts/main.py --patient_id <PATIENT_ID>


## References
1. Rahman NM, et al. A clinical score (RAPID) to identify those at risk for poor outcomes at presentation in patients with pleural infection. Chest. 2014;145(4):848-855.
2. White HD, et al. Predicting Long-Term Outcomes in Pleural Infections. Ann Am Thorac Soc. 2015;12(10):1510-1516.
3. MDCalc: https://www.mdcalc.com/calc/4014/rapid-score-pleural-infection