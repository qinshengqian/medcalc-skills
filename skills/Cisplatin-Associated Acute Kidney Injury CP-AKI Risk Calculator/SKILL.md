---
name: Cisplatin-Associated Acute Kidney Injury (CP-AKI) Risk Calculator
description: Predicts the risk of acute kidney injury (≥2-fold rise in serum creatinine or need for kidney replacement therapy within 14 days) in patients treated with intravenous cisplatin.
inputs:
  - name: age
    type: integer
    description: Patient age in years
  - name: hypertension
    type: boolean
    description: History of hypertension (Yes/No)
  - name: diabetes
    type: boolean
    description: History of diabetes mellitus (Yes/No)
  - name: cisplatin_dose
    type: float
    description: Planned cisplatin dose in mg
  - name: serum_creatinine
    type: float
    description: Most recent serum creatinine in mg/dL prior to cisplatin
  - name: albumin
    type: float
    description: Serum albumin in g/dL
  - name: magnesium
    type: float
    description: Serum magnesium in mg/dL
  - name: hemoglobin
    type: float
    description: Hemoglobin in g/dL
  - name: wbc
    type: float
    description: White blood cell count in × 10³ cells/µL
  - name: platelets
    type: float
    description: Platelet count in × 10³/µL
outputs:
  - name: cp_aki_risk_score
    type: float
    description: Total CP-AKI risk score (points)
  - name: cp_aki_risk_percent
    type: float
    description: Estimated probability of CP-AKI (%)
  - name: risk_category
    type: string
    description: Risk category (Low, Intermediate, High, Very High)
---

# Cisplatin-Associated Acute Kidney Injury (CP-AKI) Risk Calculator

## Description
This calculator predicts the risk of cisplatin-associated acute kidney injury (CP-AKI), defined as a ≥2-fold rise in serum creatinine or the need for kidney replacement therapy within 14 days following cisplatin administration. It was derived and externally validated using data from six major cancer centers.

## Clinical Use Case
Use this calculator before initiating cisplatin therapy to:
- Assess baseline risk of nephrotoxicity in patients scheduled to receive intravenous cisplatin
- Guide decisions between cisplatin vs. alternative platinum agents (e.g., carboplatin)
- Identify patients who may benefit from enhanced renal monitoring or pre-treatment optimization
- Inform shared decision-making about chemotherapy risks in geriatric and comorbid populations

## Calculation Steps
1. **Gather pre-treatment data**: Collect the most recent lab values obtained prior to cisplatin administration.
2. **Compute BSA** (if dose is per m²): Use the Mosteller formula: BSA = √(height_cm × weight_kg / 3600).
3. **Determine cisplatin dose**: Multiply dose per m² by BSA, or use the absolute planned dose in mg.
4. **Calculate risk score**: Assign points based on the following variables:
   - Age (continuous, years)
   - History of hypertension (Yes: +7 points)
   - History of diabetes mellitus (Yes: +6 points)
   - Serum creatinine (continuous, mg/dL)
   - Albumin (continuous, g/dL; lower values increase risk)
   - Magnesium (continuous, mg/dL; lower values increase risk)
   - Hemoglobin (continuous, g/dL; lower values increase risk)
   - WBC (continuous, × 10³/µL; higher values increase risk)
   - Platelet count (<150 × 10³/µL increases risk)
   - Cisplatin dose (continuous, mg; higher dose increases risk)
5. **Convert score to probability**: Apply the logistic regression model to estimate the percentage probability of CP-AKI.
6. **Classify risk category**:
   - Low risk: <10%
   - Intermediate risk: 10–20%
   - High risk: 20–35%
   - Very High risk: >35%

## Interpretation
- **Low risk (<10%)**: Standard monitoring; cisplatin generally appropriate.
- **Intermediate risk (10–20%)**: Enhanced hydration and monitoring; consider risk-benefit discussion.
- **High risk (20–35%)**: Strong consideration of carboplatin or dose reduction; aggressive hydration and magnesium repletion.
- **Very High risk (>35%)**: Cisplatin generally avoided; carboplatin preferred unless clinical circumstances mandate cisplatin.

## How to Run
bash
python "Cisplatin-Associated Acute Kidney Injury CP-AKI Risk Calculator/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Gupta S, Leaf DE, et al. Derivation and external validation of a simple risk score for cisplatin-associated acute kidney injury. BMJ. 2024;384:e077169.
- MDCalc: https://www.mdcalc.com/calc/10585/cisplatin-associated-acute-kidney-injury-cp-aki-risk-calculator
- KidneyCalc: https://kidneycalc.org/cp-aki-calculator/