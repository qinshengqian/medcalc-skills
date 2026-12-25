---
name: Centor Score (Modified/McIsaac) for Strep Pharyngitis
description: Calculates the modified Centor (McIsaac) score to estimate the probability of group A streptococcal pharyngitis in patients presenting with sore throat, guiding decisions on rapid antigen testing vs. empiric antibiotic therapy.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to retrieve clinical data from the EHR
outputs:
  - name: score
    type: integer
    description: Total Centor/McIsaac score (0-5)
  - name: probability
    type: string
    description: Estimated probability of GAS pharyngitis based on score
  - name: recommendation
    type: string
    description: Recommended management strategy based on the score
---

# Centor Score (Modified/McIsaac) for Strep Pharyngitis

## Description
The modified Centor score (also known as the McIsaac score) is a clinical decision rule used to estimate the probability of group A streptococcal (GAS) pharyngitis in patients presenting with sore throat. It adds an age modifier to the original Centor criteria, recognizing that GAS pharyngitis is more common in children and less common in adults over 44.

## Clinical Use Case
Used in outpatient/urgent care settings for patients presenting with acute pharyngitis to determine:
- Whether to obtain a rapid antigen detection test (RADT) or throat culture
- Whether empiric antibiotic therapy is warranted
- When supportive care alone may be appropriate

## Calculation Steps
Assign one point for each of the following criteria:

| Criterion | Points |
|-----------|--------|
| Fever > 38°C (100.4°F) | +1 |
| Absence of cough | +1 |
| Swollen and tender anterior cervical lymph nodes | +1 |
| Tonsillar exudate or swelling | +1 |
| Age 3-14 years | +1 |
| Age 15-44 years | 0 |
| Age ≥ 45 years | -1 |

Total score ranges from -1 to 5.

## Interpretation

| Score | Estimated GAS Probability | Recommendation |
|-------|--------------------------|----------------|
| -1 to 0 | ~1-2.5% | No testing or antibiotics; supportive care |
| 1 | ~5-10% | Consider testing; no empiric antibiotics |
| 2 | ~11-17% | Test (RADT ± culture); treat only if positive |
| 3 | ~28-35% | Test (RADT ± culture); treat only if positive, or consider empiric therapy |
| 4 | ~51-53% | Test (RADT); consider empiric therapy or treat if positive |
| 5 | ~52-63% | Consider empiric therapy or test and treat if positive |

## How to Run
bash
python "Centor Score Modified McIsaac for Strep Pharyngitis/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Centor RM, Witherspoon JM, Dalton HP, Brody CE, Link K. The diagnosis of strep throat in adults in the emergency room. Med Decis Making. 1981;1(3):239-246.
2. McIsaac WJ, White D, Tannenbaum D, Low DE. A clinical score to reduce unnecessary antibiotic use in patients with sore throat. CMAJ. 1998;158(1):75-83.
3. Aalbers J, O'Brien KK, Chan WS, et al. Predicting streptococcal pharyngitis in adults in primary care: a systematic review of the diagnostic accuracy of symptoms and signs and validation of the Centor score. BMC Med. 2011;9:67.