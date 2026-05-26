---
name: FeverPAIN Score for Strep Pharyngitis
description: Clinical prediction rule for estimating the probability of streptococcal pharyngitis based on 5 clinical criteria
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
outputs:
  - name: fever_last_24h
    type: integer
    description: Whether patient had fever in last 24 hours (0 or 1)
  - name: purulent_tonsils
    type: integer
    description: Whether purulent tonsils/exudates present (0 or 1)
  - name: attend_rapidly
    type: integer
    description: Whether patient sought care within 3 days of symptom onset (0 or 1)
  - name: inflamed_pharynx
    type: integer
    description: Whether pharyngeal inflammation/erythema present (0 or 1)
  - name: no_cough_cold
    type: integer
    description: Whether patient has absence of cough and cold symptoms (0 or 1)
  - name: total_score
    type: integer
    description: Total FeverPAIN score (0-5)
  - name: probability_category
    type: string
    description: Risk category based on score
  - name: strep_probability
    type: string
    description: Estimated probability of streptococcal infection
---

# FeverPAIN Score for Strep Pharyngitis

## Description
The FeverPAIN score is a validated clinical prediction rule for estimating the probability of Group A Streptococcal (GAS) pharyngitis in patients presenting with sore throat. It was developed by Clinch et al. (2013) and is recommended by NICE guidelines as an alternative to the Centor score.

## Clinical Use Case
Used in primary care and urgent care settings to assess the likelihood of streptococcal pharyngitis and guide decisions about antibiotic prescribing, rapid antigen testing, or throat culture.

## Calculation Steps
The FeverPAIN score assigns 1 point for each of the following 5 criteria:

| Criterion | Points |
|-----------|--------|
| **F**ever in the last 24 hours | 1 |
| **P**urulent (white exudates on) tonsils | 1 |
| **A**ttend rapidly (within 3 days of symptom onset) | 1 |
| **I**nflamed (erythematous) pharynx | 1 |
| **N**o cough or cold symptoms | 1 |

**Total Score**: Sum of all criteria (range 0–5)

## Interpretation

| Score | Strep Probability | Management Recommendation |
|-------|-------------------|--------------------------|
| 0–1 | ~17–18% (Low) | No antibiotic; consider supportive care only |
| 2–3 | ~34–40% (Medium) | Consider rapid test; delayed antibiotic prescription |
| 4–5 | ~62–65% (High) | Consider immediate antibiotic or rapid test to confirm |

## How to Run
bash
python "FeverPAIN Score for Strep Pharyngitis/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Clinch B, et al. FeverPAIN: a clinical prediction rule for streptococcal pharyngitis. BMJ. 2013;346:f1392.
2. NICE Guidelines NG84: Sore throat (acute): antimicrobial prescribing (January 2018).
3. Little P, et al. Validation of a clinical score to reduce antibiotic prescribing in sore throat. BMJ. 2013;346:f1392.