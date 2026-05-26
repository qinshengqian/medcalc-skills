---
name: Seattle Heart Failure Model
description: Predicts 1- and 3-year survival in heart failure patients using clinical, laboratory, pharmacological, and device variables. Therapy-aware model that can estimate the impact of treatment interventions on prognosis.
inputs:
  - name: age
    type: integer
    description: Patient age in years
  - name: gender
    type: string
    description: Patient gender (Male/Female)
  - name: nyha_class
    type: integer
    description: NYHA functional class (I-IV)
  - name: ejection_fraction
    type: integer
    description: Left ventricular ejection fraction in percent
  - name: ischemic_etiology
    type: boolean
    description: Whether heart failure etiology is ischemic
  - name: sbp
    type: integer
    description: Systolic blood pressure in mmHg
  - name: sodium
    type: float
    description: Serum sodium in mEq/L
  - name: hemoglobin
    type: float
    description: Hemoglobin in g/dL
  - name: bun
    type: float
    description: Blood urea nitrogen in mg/dL
  - name: lymphocyte_pct
    type: float
    description: Lymphocyte percentage
  - name: uric_acid
    type: float
    description: Uric acid in mg/dL
  - name: total_cholesterol
    type: integer
    description: Total cholesterol in mg/dL
  - name: weight_kg
    type: float
    description: Patient weight in kilograms
  - name: furosemide_dose
    type: float
    description: Daily furosemide-equivalent dose in mg
  - name: using_acei_arb_arni
    type: boolean
    description: Whether patient is on ACE inhibitor, ARB, or ARNI
  - name: using_beta_blocker
    type: boolean
    description: Whether patient is on beta-blocker
  - name: using_spironolactone
    type: boolean
    description: Whether patient is on K-sparing diuretic (MRA)
  - name: using_statins
    type: boolean
    description: Whether patient is on statins
  - name: using_allopurinol
    type: boolean
    description: Whether patient is on allopurinol
  - name: has_icd
    type: boolean
    description: Whether patient has implantable cardioverter-defibrillator
  - name: has_biv_pacing
    type: boolean
    description: Whether patient has biventricular pacemaker (CRT-P)
outputs:
  - name: survival_1yr
    type: float
    description: Predicted 1-year survival probability (0-1)
  - name: survival_3yr
    type: float
    description: Predicted 3-year survival probability (0-1)
  - name: mortality_1yr
    type: float
    description: Predicted 1-year mortality probability (0-100%)
  - name: mortality_3yr
    type: float
    description: Predicted 3-year mortality probability (0-100%)
  - name: linear_predictor
    type: float
    description: Linear predictor score from the Cox model
---

# Seattle Heart Failure Model

## Description
The Seattle Heart Failure Model (SHFM) is a validated prognostic model that predicts 1-, 2-, and 3-year survival in patients with heart failure. It incorporates clinical, laboratory, pharmacological, and device variables to provide individualized survival estimates. A unique feature of the SHFM is its ability to model the impact of therapeutic interventions on projected survival.

## Clinical Use Case
- Estimating prognosis in patients with established heart failure (HFrEF and HFpEF)
- Guiding discussions with patients and families about expected disease trajectory
- Evaluating the potential survival benefit of adding or modifying therapies (e.g., adding SGLT2 inhibitor, implanting ICD/CRT)
- Informing decisions about advanced therapy referral (transplant, LVAD) and goals of care

## Calculation Steps
1. **Gather clinical inputs**: Age, gender, NYHA class, LVEF, ischemic etiology, SBP
2. **Gather laboratory values**: Sodium, hemoglobin, BUN, lymphocyte %, uric acid, total cholesterol
3. **Gather medication data**: ACEi/ARB/ARNI, beta-blocker, MRA (K-sparing diuretic), statins, allopurinol, loop diuretic dose
4. **Gather device data**: ICD, biventricular pacemaker status
5. **Calculate the linear predictor (LP)**: Sum of each coefficient × covariate value
6. **Apply baseline survival**: Use the formula S(t) = S₀(t)^exp(LP) where S₀(1yr) = 0.884 and S₀(3yr) = 0.674
7. **Derive mortality**: Mortality = 1 - Survival

## Interpretation
- **Higher LP values** indicate worse prognosis (higher mortality risk)
- **Lower LP values** indicate better prognosis
- The model is therapy-aware: adding beneficial medications or devices reduces the LP and improves projected survival
- Typical 1-year mortality for HFrEF ranges from 5-40% depending on risk profile
- The model can be used to simulate the impact of adding interventions by toggling medication/device inputs

## Key Variables and Their Impact
- **LVEF**: Lower EF increases mortality risk
- **NYHA Class**: Higher class substantially increases risk (Class IV has the largest coefficient)
- **SBP**: Lower systolic BP increases risk
- **Sodium**: Hyponatremia increases risk
- **Medications**: ACEi/ARB/ARNI, beta-blockers, MRAs, and statins all reduce mortality risk
- **Devices**: ICD and CRT reduce mortality risk

## References
- Levy WC, Mozaffarian D, Linker DT, et al. The Seattle Heart Failure Model: prediction of survival in heart failure. Circulation. 2006;113(11):1424-1433.
- Seattle Heart Failure Model online calculator: https://depts.washington.edu/shfm/

## How to Run

python Seattle\ Heart\ Failure\ Model/scripts/main.py --patient_id <PATIENT_ID>
