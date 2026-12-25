---
name: Mehran Score for Post-PCI Contrast Nephropathy
description: Predicts the risk of contrast-induced nephropathy (CIN) and need for dialysis after percutaneous coronary intervention (PCI)
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR system
outputs:
  - name: mehran_score
    type: float
    description: Total Mehran risk score
  - name: risk_category
    type: string
    description: Risk category (Low, Moderate, High, Very High)
  - name: cin_risk
    type: float
    description: Probability of contrast-induced nephropathy (%)
  - name: dialysis_risk
    type: float
    description: Probability of needing dialysis (%)
---

# Mehran Score for Post-PCI Contrast Nephropathy

## Description
The Mehran Score is a validated risk prediction model for contrast-induced nephropathy (CIN) following percutaneous coronary intervention (PCI). It was developed by Mehran et al. (JACC 2004) and incorporates 8 clinical and procedural variables to stratify patients into risk categories for CIN and post-procedural dialysis.

## Clinical Use Case
Used prior to coronary angiography or PCI to assess the risk of contrast-induced nephropathy, guide hydration strategies, determine need for contrast minimization, and inform intensity of renal monitoring post-procedure.

## Calculation Steps
1. **Hypotension** (SBP <80 mmHg for ≥1 hour requiring inotropes or IABP): 5 points
2. **Intra-aortic balloon pump (IABP)**: 5 points
3. **Congestive heart failure** (NYHA Class III/IV or history of pulmonary edema): 5 points
4. **Age >75 years**: 4 points
5. **Anemia** (Hematocrit <39% for men, <36% for women): 3 points
6. **Diabetes mellitus**: 3 points
7. **Contrast media volume** (per 100 mL): 1 point per 100 mL
8. **Renal function impairment** (use eGFR preferred, or creatinine >1.5 mg/dL):
   - eGFR 40–59 mL/min/1.73m²: 2 points
   - eGFR 20–39 mL/min/1.73m²: 4 points
   - eGFR <20 mL/min/1.73m²: 6 points
   - OR Creatinine >1.5 mg/dL (if eGFR unavailable): 4 points

## Interpretation
| Risk Category | Score Range | CIN Risk | Dialysis Risk |
|---------------|-------------|----------|---------------|
| Low | ≤5 | 7.5% | 0.04% |
| Moderate | 6–10 | 14.0% | 0.12% |
| High | 11–15 | 26.1% | 1.09% |
| Very High | ≥16 | 57.3% | 12.8% |

## How to Run
bash
python "Mehran Score for Post-PCI Contrast Nephropathy/scripts/main.py" --patient_id <PATIENT_ID>


## References
Mehran R, Aymong ED, Nikolsky E, et al. A simple risk score for prediction of contrast-induced nephropathy after percutaneous coronary intervention. J Am Coll Cardiol. 2004;44(7):1393-1399.