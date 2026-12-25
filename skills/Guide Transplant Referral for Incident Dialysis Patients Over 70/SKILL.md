---
name: Guide Transplant Referral for Incident Dialysis Patients Over 70
description: Predicts mortality risk for incident dialysis patients aged 70+ to guide renal transplant referral decisions
inputs:
  - name: sex
    type: string
    description: Patient sex (Male/Female)
  - name: age
    type: integer
    description: Age at dialysis initiation (years)
  - name: ethnicity
    type: string
    description: Ethnicity (White/non-White)
  - name: primary_kidney_disease
    type: string
    description: Primary cause of kidney disease (e.g., Diabetic nephropathy, Hypertensive nephrosclerosis, Glomerulonephritis, Other)
  - name: bmi
    type: float
    description: Body Mass Index (kg/m²); set to None if unavailable
  - name: previous_employment
    type: string
    description: Employment status before dialysis (Employed/Retired/Unemployed)
  - name: pre_dialysis_care
    type: boolean
    description: Whether patient received nephrology care before dialysis initiation
  - name: dialysis_access
    type: string
    description: Dialysis access type (Tunneled catheter/AV fistula/AV graft)
  - name: chf
    type: boolean
    description: Congestive heart failure present
  - name: atherosclerotic_heart_disease
    type: boolean
    description: Atherosclerotic heart disease present
  - name: other_cardiac
    type: boolean
    description: Other cardiac disease present
  - name: cva_tia
    type: boolean
    description: History of cerebrovascular accident or TIA
  - name: pvd
    type: boolean
    description: Peripheral vascular disease present
  - name: hypertension
    type: boolean
    description: Hypertension present
  - name: amputation
    type: boolean
    description: History of amputation
  - name: insulin_diabetes
    type: boolean
    description: Insulin-dependent diabetes present
  - name: copd
    type: boolean
    description: COPD present
  - name: tobacco_use
    type: boolean
    description: Current tobacco use
  - name: cancer
    type: boolean
    description: Active cancer present
  - name: immobility
    type: boolean
    description: Patient is immobile or requires assistive device for mobility
  - name: adl_assistance
    type: boolean
    description: Needs assistance with activities of daily living
  - name: institutionalized
    type: boolean
    description: Patient is institutionalized (nursing home/facility)
  - name: albumin
    type: float
    description: Serum albumin level (g/dL)
outputs:
  - name: total_score
    type: integer
    description: Total risk score (sum of all weighted points)
  - name: risk_category
    type: string
    description: Mortality risk category (Low/Intermediate/High)
  - name: transplant_referral_recommendation
    type: string
    description: Guidance on whether transplant referral is appropriate
---

# Guide Transplant Referral for Incident Dialysis Patients Over 70

## Description
This clinical prediction score was developed based on USRDS dialysis data to guide referral of elderly dialysis patients (aged ≥70) for kidney transplant evaluation. Given that transplant waiting times can exceed 5 years without a living donor, the tool helps identify patients with sufficient expected survival to benefit from transplant listing.

## Clinical Use Case
- Use for incident dialysis patients aged 70 years or older
- Helps determine whether transplant referral is appropriate based on predicted mortality risk
- Informs goals-of-care discussions and prognostic conversations with families
- Guides resource allocation for transplant evaluation

## Calculation Steps

### Scoring Algorithm

| Variable | Condition | Points |
|----------|-----------|--------|
| Sex | Male | 1 |
| Age | >75 years | 2 |
| Age | 70–75 years | 1 |
| Ethnicity | Non-White | 1 |
| Primary kidney disease | Diabetic nephropathy | 1 |
| BMI | <22 kg/m² | 1 |
| Previous employment | Retired/Unemployed | 1 |
| Pre-dialysis nephrology care | No | 1 |
| Dialysis access | Tunneled catheter | 2 |
| Dialysis access | AV graft | 1 |
| CHF | Present | 2 |
| Atherosclerotic heart disease | Present | 1 |
| Other cardiac disease | Present | 1 |
| CVA/TIA | Present | 1 |
| PVD | Present | 1 |
| Hypertension | Present | 0 |
| Amputation | Present | 2 |
| Insulin-dependent diabetes | Present | 1 |
| COPD | Present | 1 |
| Tobacco use | Current | 1 |
| Cancer | Present | 2 |
| Immobility | Present | 2 |
| ADL assistance needed | Present | 2 |
| Institutionalized | Present | 2 |
| Albumin | <3.0 g/dL | 2 |
| Albumin | 3.0–4.0 g/dL | 1 |

### Risk Stratification

| Total Score | Risk Category | Transplant Referral Guidance |
|-------------|--------------|---------------------------|
| 0–3 | Low | Transplant referral appropriate; likely to survive >5 years on dialysis |
| 4–6 | Intermediate | Consider transplant referral; moderate mortality risk; individualize decision |
| ≥7 | High | Transplant referral likely futile; high near-term mortality; focus on quality of life and conservative management |

## Interpretation
- **Low Risk (0–3 points)**: Patient has a high probability of surviving beyond 5 years on dialysis, making transplant referral appropriate.
- **Intermediate Risk (4–6 points)**: Patient has moderate mortality risk; transplant referral may be considered but requires shared decision-making considering individual circumstances.
- **High Risk (≥7 points)**: Patient has high near-term mortality risk on dialysis; transplant referral is unlikely to be beneficial as waiting times typically exceed expected survival. Focus on palliative approaches and quality of life.

## References
1. Chen LX, et al. A Clinical Prediction Score to Guide Referral of Elderly Dialysis Patients for Kidney Transplant Evaluation. Kidney Int Rep. 2017;2(4):601-609. doi:10.1016/j.ekir.2017.02.014
2. Dusseux E, et al. A simple clinical tool to inform the decision-making process to refer elderly incident dialysis patients for kidney transplant evaluation. Kidney Int. 2015;88(3):578-589.

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>
