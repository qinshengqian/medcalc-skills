---
name: Age-Adjusted ESR/CRP for Rheumatoid Arthritis
description: Determines which inflammatory marker (ESR or CRP) is more reliable for RA disease activity assessment by adjusting ESR for age and sex, and comparing both markers against their appropriate reference ranges.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to retrieve demographics and lab data from the EHR
outputs:
  - name: esr_value
    type: float
    description: Patient's measured ESR in mm/hr
  - name: crp_value
    type: float
    description: Patient's measured CRP in mg/L
  - name: age
    type: integer
    description: Patient's age in years
  - name: sex
    type: string
    description: Patient's biological sex (Male/Female)
  - name: esr_upper_limit_standard
    type: float
    description: Standard (non-adjusted) upper limit of normal for ESR
  - name: esr_upper_limit_age_adjusted
    type: float
    description: Age-adjusted upper limit of normal for ESR
  - name: esr_elevated_standard
    type: boolean
    description: Whether ESR is elevated by standard reference range
  - name: esr_elevated_age_adjusted
    type: boolean
    description: Whether ESR is elevated by age-adjusted reference range
  - name: crp_elevated
    type: boolean
    description: Whether CRP is elevated above standard reference range
  - name: recommended_marker
    type: string
    description: Which inflammatory marker is recommended for disease activity calculation (ESR, CRP, or either)
  - name: interpretation
    type: string
    description: Clinical interpretation of the age-adjusted ESR/CRP assessment
---

# Age-Adjusted ESR/CRP for Rheumatoid Arthritis

## Description
This calculator evaluates whether ESR or CRP is the more reliable inflammatory marker for assessing disease activity in rheumatoid arthritis, accounting for the well-documented physiological increase in ESR with age, particularly in women.

## Clinical Use Case
When calculating formal disease activity scores (e.g., DAS28) in RA patients, clinicians must choose between ESR-based and CRP-based versions. ESR normally increases with age due to age-related changes in plasma proteins (especially fibrinogen and immunoglobulins). An ESR that appears borderline elevated by standard reference ranges may actually be within normal limits when adjusted for age and sex, leading to overestimation of disease activity. This is particularly relevant for middle-aged and older women, where the standard ESR upper limit may be inappropriately low.

## Calculation Steps

### Step 1: Retrieve Patient Data
- Obtain patient age, sex, ESR (mm/hr), and CRP (mg/L) from the EHR

### Step 2: Calculate Age-Adjusted ESR Upper Limit
The established formula for age-adjusted ESR upper limit of normal:
- **Males**: Age / 2 mm/hr
- **Females**: (Age + 10) / 2 mm/hr

This formula derives from the classic reference by Miller et al. and accounts for the higher baseline ESR in females and the progressive increase with age.

### Step 3: Compare ESR Against Both Reference Ranges
- Standard upper limit: ~20 mm/hr for females, ~15 mm/hr for males (historical)
- Age-adjusted upper limit: as calculated above

### Step 4: Compare CRP Against Standard Reference
- Standard CRP upper limit: typically 10 mg/L (or 5 mg/L for high-sensitivity CRP)
- CRP is NOT significantly affected by age or sex

### Step 5: Determine Recommended Marker
- If ESR is elevated by standard range but NOT by age-adjusted range, CRP is the preferred marker (ESR age-variant may overestimate inflammation)
- If both ESR and CRP are concordant, either marker may be used
- If ESR is elevated even by age-adjusted standards, ESR remains valid
- CRP is generally preferred when there is discordance, as it is not affected by age, sex, or hematologic variables that affect ESR

## Interpretation
- **ESR age-adjusted normal but standard elevated**: The apparent ESR elevation is likely age-related rather than inflammatory; CRP should be the primary marker for disease activity scoring.
- **Both ESR and CRP elevated**: Concordant inflammation; either marker is valid for disease activity assessment.
- **CRP elevated but ESR normal (even by standard)**: May indicate early or localized inflammation where CRP is more sensitive; use CRP-based disease activity scores.
- **ESR elevated by age-adjusted range**: True ESR elevation beyond age effect; ESR is valid for disease activity scoring.

## References
1. Miller A, Green M, Robinson D. Simple rule for calculating normal erythrocyte sedimentation rate. BMJ. 1983;286(6371):1166.
2. Bottiger LE, Svedberg CA. Normal erythrocyte sedimentation rate and age. Br Med J. 1967;2(5544):85-87.
3. Wolfe F, Michaud K. The effect of age and sex on the erythrocyte sedimentation rate in rheumatoid arthritis. J Rheumatol. 2005;32(11):2103-2108.
4. Aletaha D, et al. 2010 Rheumatoid arthritis classification criteria: an American College of Rheumatology/European League Against Rheumatism collaborative initiative. Ann Rheum Dis. 2010;69(9):1580-1588.

## How to Run
bash
python Age-Adjusted\ ESR-CRP\ for\ Rheumatoid\ Arthritis/scripts/main.py --patient_id <PATIENT_ID>
