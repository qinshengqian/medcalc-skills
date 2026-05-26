---
name: ROKS - Recurrence Of Kidney Stone (2014)
description: Predicts the risk of recurrent symptomatic kidney stones after a first symptomatic stone episode using clinical and imaging variables.
inputs:
  - name: age
    type: integer
    description: Patient age in years
  - name: gender
    type: string
    description: Patient gender (Male/Female)
  - name: race
    type: string
    description: Patient race/ethnicity (e.g., White, Black, Asian, Hispanic, Other)
  - name: family_history
    type: boolean
    description: Family history of kidney stones
  - name: gross_hematuria
    type: boolean
    description: Presence of gross hematuria at presentation
  - name: stone_composition
    type: string
    description: Stone composition - brushite, struvite, or uric acid (null if unknown or other)
  - name: symptomatic_uvj_stone
    type: boolean
    description: Symptomatic ureterovesical junction stone on imaging
  - name: symptomatic_renal_pelvic_or_lower_pole_stone
    type: boolean
    description: Symptomatic renal pelvic or lower pole stone on imaging
  - name: concurrent_asymptomatic_stone
    type: boolean
    description: Concurrent asymptomatic stone on imaging
  - name: prior_incidental_stone
    type: boolean
    description: Prior incidental (asymptomatic) stone documented
  - name: prior_suspected_stone_event
    type: boolean
    description: Prior suspected kidney stone event with no stone seen
outputs:
  - name: roks_score
    type: integer
    description: Total ROKS prediction score (0-11)
  - name: recurrence_probability_2yr
    type: float
    description: Estimated 2-year recurrence probability
  - name: recurrence_probability_5yr
    type: float
    description: Estimated 5-year recurrence probability
  - name: recurrence_probability_10yr
    type: float
    description: Estimated 10-year recurrence probability
  - name: high_risk
    type: boolean
    description: Whether the patient is classified as high risk (score >= 6)
---

# ROKS - Recurrence Of Kidney Stone (2014)

## Description
The Recurrence Of Kidney Stone (ROKS) nomogram predicts the risk of a second symptomatic kidney stone episode after a first symptomatic stone event. It was developed from a historical cohort study of 2,239 first-time symptomatic kidney stone formers in Olmsted County, Minnesota, USA (1984-2003) with follow-up through 2012.

## Clinical Use Case
This tool is used at the time of a patient's first symptomatic kidney stone episode to estimate their likelihood of recurrence over 2, 5, and 10 years. It helps guide discussions about preventive strategies and follow-up intensity.

## Calculation Steps
1. Assign points based on the following variables:
   - Age < 30 years: +2 points
   - Male gender: +1 point
   - White race: +1 point
   - Family history of kidney stones: +1 point
   - Gross hematuria at presentation: +1 point
   - Brushite, struvite, or uric acid stone composition: +1 point
   - Symptomatic ureterovesical junction stone: +1 point
   - Symptomatic renal pelvic or lower pole stone: +1 point
   - Concurrent asymptomatic stone on imaging: +1 point
   - Prior incidental (asymptomatic) stone: +1 point
   - Prior suspected kidney stone event (no stone seen): +1 point
2. Sum points to get total ROKS score (range 0-11)
3. Apply logistic regression model: log-odds = -3.3 + 0.4 × ROKS score
4. Convert to probability: P = 1 / (1 + exp(-log-odds)) for 10-year risk
5. Estimate 2-year risk as ~40% of 10-year risk and 5-year risk as ~70% of 10-year risk

## Interpretation
- ROKS score 0-3: Low recurrence risk (10-year probability <20%)
- ROKS score 4-5: Moderate recurrence risk (10-year probability 20-30%)
- ROKS score 6-8: High recurrence risk (10-year probability 30-45%)
- ROKS score 9-11: Very high recurrence risk (10-year probability >45%)

Patients with high risk (score ≥6) should be considered for more aggressive metabolic workup and preventive measures including dietary modifications, increased fluid intake, and potentially pharmacological prophylaxis.

## How to Run

python "ROKS - Recurrence Of Kidney Stone (2014)/scripts/main.py" --patient_id <PATIENT_ID>


## References
Rule AD, Lieske JC, Li X, Melton LJ, Krambeck AE, Bergstralh EJ. The ROKS nomogram for predicting a second symptomatic stone episode. J Am Soc Nephrol. 2014;25(12):2878-86.

Singh P, Enders FT, Vaughan LE, et al. Stone composition among first-time symptomatic kidney stone formers in the community. Mayo Clin Proc. 2015;90(9):1356-65.