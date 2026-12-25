---
name: Clinical outcomes in CKD with severely decreased GFR
description: Estimate likelihood of clinical outcomes (kidney failure requiring dialysis, cardiovascular events, death) and their timing in people with severely decreased GFR (CKD stage G4/G5).
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR database
  - name: age
    type: integer
    description: Patient age in years (30-85)
  - name: sex
    type: string
    description: Patient sex (Male/Female)
  - name: eGFR
    type: float
    description: Estimated glomerular filtration rate in mL/min/1.73m²
  - name: systolic_bp
    type: integer
    description: Systolic blood pressure in mmHg
  - name: cvd_history
    type: boolean
    description: History of cardiovascular disease
  - name: diabetes
    type: boolean
    description: Diabetes mellitus diagnosis
  - name: uacr
    type: integer
    description: Urine albumin-to-creatinine ratio in mg/g
  - name: smoking
    type: boolean
    description: Smoking history
  - name: risk_horizon
    type: integer
    description: Risk prediction horizon in years (2, 5, or 10)
outputs:
  - name: risk_eskd
    type: float
    description: Predicted risk of kidney failure requiring renal replacement therapy
  - name: risk_cvd
    type: float
    description: Predicted risk of major cardiovascular event
  - name: risk_death
    type: float
    description: Predicted risk of all-cause death
---

# Clinical Outcomes in CKD with Severely Decreased GFR

## Description
Patients with CKD and severely decreased glomerular filtration rate (GFR < 30 mL/min/1.73m², stages G4-G5) are at high risk for kidney failure requiring renal replacement therapy, cardiovascular events, and death. This calculator estimates the probability and timing of these clinical outcomes using competing risk regression models, random effects meta-analysis, and Markov processes with Monte Carlo simulations, based on data from 264,296 individuals in 30 countries participating in the Chronic Kidney Disease Prognosis Consortium (CKDPC).

## Clinical Use Case
- Counseling patients with CKD stage G4/G5 about prognosis and expected disease trajectory
- Guiding shared decision-making around conservative management vs. renal replacement therapy
- Determining urgency of dialysis access planning and nephrology referral
- Informing medication dosing decisions based on projected functional decline
- Identifying patients who may benefit from more aggressive risk factor modification

## Calculation Steps
1. Retrieve patient demographics (age, sex), vitals (systolic BP), laboratory data (eGFR, UACR), and comorbidities (CVD, diabetes, smoking) from the EHR
2. Apply the CKDPC competing risk model coefficients for each outcome (ESKD, CVD, death)
3. Compute linear predictors using patient-specific risk factors
4. Apply baseline hazards for the specified risk horizon (2, 5, or 10 years)
5. Generate probability estimates for each clinical outcome

## Interpretation
- **Kidney Failure Risk (ESKD):** Probability of progressing to dialysis or transplantation within the risk horizon. Values >20% at 2 years suggest high likelihood of needing renal replacement therapy and warrant early access planning.
- **Cardiovascular Event Risk:** Probability of major CV event (MI, stroke, heart failure hospitalization). In severe CKD, CV risk often exceeds ESKD risk, especially with diabetes and existing CVD.
- **Death Risk:** All-cause mortality probability. Competing risk of death may reduce the observed incidence of ESKD, as patients may die before reaching kidney failure.
- **Key considerations:** During acute kidney injury (AKI) on CKD, the current eGFR reflects both acute and chronic components. The baseline (stable) eGFR should be used for chronic prognostication when available.

## How to Run
bash
python Clinical outcomes in CKD with severely decreased GFR/scripts/main.py --patient_id <PATIENT_ID>


The script outputs 2-year, 5-year, and 10-year risk estimates for all three outcomes. During AKI on CKD, consider using the baseline (stable) eGFR rather than the current AKI-depressed eGFR for chronic prognostication.

## References
- Grams ME, Sang Y, Ballew SH, Carrero JJ, Djurdjev O, Heerspink HJL et al. Predicting timing of clinical outcomes in patients with chronic kidney disease and severely decreased glomerular filtration rate. Kidney International 2018, 93(6):1442-1451.
- Chronic Kidney Disease Prognosis Consortium (CKDPC): https://www.ckdpc.org/
- KDIGO 2024 Clinical Practice Guideline for the Evaluation and Management of Chronic Kidney Disease