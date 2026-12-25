---
name: Centor Score (Modified/McIsaac) for Strep Pharyngitis
description: Predicts the probability of Group A Strep pharyngitis based on clinical criteria and age to guide testing and treatment decisions.
inputs:
  - name: tonsillar_exudate
    type: boolean
    description: Presence of tonsillar exudate or swelling
  - name: tender_cervical_lymphadenopathy
    type: boolean
    description: Presence of tender anterior cervical lymph nodes
  - name: fever
    type: boolean
    description: Fever >38°C (100.4°F)
  - name: absence_of_cough
    type: boolean
    description: Absence of cough
  - name: age
    type: integer
    description: Patient age in years
outputs:
  - name: centor_score
    type: integer
    description: Total Centor Score (0-5)
  - name: risk_category
    type: string
    description: Risk category and recommended management
  - name: strep_probability
    type: string
    description: Estimated probability of Group A Strep
---

# Centor Score (Modified/McIsaac) for Strep Pharyngitis

## Description
The Modified Centor Score (also known as the McIsaac Score) is a clinical decision rule used to estimate the probability of Group A Streptococcus (GAS) pharyngitis in patients presenting with sore throat. It modifies the original Centor criteria by incorporating age as a variable.

## Clinical Use Case
Use this score for patients presenting with acute pharyngitis/sore throat to determine the need for rapid antigen testing, throat culture, or empiric antibiotic therapy.

## Calculation Steps
1. Assess each of the following criteria and assign points:
   - Tonsillar exudate or swelling: +1 point
   - Tender anterior cervical lymphadenopathy: +1 point
   - Fever >38°C (100.4°F): +1 point
   - Absence of cough: +1 point
   - Age adjustment:
     - <15 years: +1 point
     - 15-44 years: 0 points
     - ≥45 years: -1 point
2. Sum the points to get the total score (range: -1 to 5)

## Interpretation
| Score | Strep Probability | Recommendation |
|-------|-------------------|----------------|
| 0-1   | 1-2.5%           | No testing or antibiotic needed; consider supportive care |
| 2     | 4-6%             | Optional rapid antigen test; if negative, no culture needed |
| 3     | 11-17%           | Obtain rapid antigen test; if negative, perform throat culture; if positive, treat |
| 4-5   | 25-30%           | Obtain rapid antigen test; if negative, perform throat culture; consider empiric treatment |

## References
- McIsaac WJ, White D, Tannenbaum D, Low DE. A clinical score to reduce unnecessary antibiotic use in patients with sore throat. CMAJ. 1998;148(1):75-83.
- Centor RM, Witherspoon JM, Dalton HP, Brody CE, Link K. The diagnosis of strep throat in adults in the emergency room. Med Decis Making. 1981;1(3):239-246.

## How to Run
bash
python Centor Score Modified-McIsaac for Strep Pharyngitis/scripts/main.py --patient_id <PATIENT_ID>
