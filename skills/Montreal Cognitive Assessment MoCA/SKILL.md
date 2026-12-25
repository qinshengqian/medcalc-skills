---
name: Montreal Cognitive Assessment (MoCA)
description: Assesses cognitive function across multiple domains (visuospatial/executive, naming, attention, language, abstraction, delayed recall, orientation) for screening mild cognitive impairment and dementia.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to query the EHR database for clinical data.
outputs:
  - name: total_score
    type: integer
    description: Total MoCA score out of 30 (with education adjustment if applicable).
  - name: visuospatial_executive_score
    type: integer
    description: Score for trail-making, cube copy, and clock drawing (0-5).
  - name: naming_score
    type: integer
    description: Score for naming three animals (0-3).
  - name: attention_score
    type: integer
    description: Score for digit span, serial 7s, and letter tapping (0-6).
  - name: language_score
    type: integer
    description: Score for sentence repetition and verbal fluency (0-3).
  - name: abstraction_score
    type: integer
    description: Score for similarity task (0-2).
  - name: delayed_recall_score
    type: integer
    description: Score for 5-word delayed recall (0-5).
  - name: orientation_score
    type: integer
    description: Score for orientation to date, month, year, day, place, city (0-6).
  - name: education_bonus
    type: integer
    description: 1-point bonus if education ≤ 12 years.
  - name: interpretation
    type: string
    description: Clinical interpretation of the MoCA score.
---

# Montreal Cognitive Assessment (MoCA)

## Description
The Montreal Cognitive Assessment (MoCA) is a rapid screening instrument for mild cognitive impairment. It assesses multiple cognitive domains: visuospatial/executive function, naming, attention, language, abstraction, delayed recall, and orientation. The maximum score is 30 points; a score of 26 or above is considered normal.

## Clinical Use Case
Used to screen for mild cognitive impairment (MCI) and early dementia in patients with known or suspected neurological conditions, including brain tumors, metastatic disease, stroke, and neurodegenerative disorders. Particularly useful when cognitive changes may affect treatment decisions and capacity assessment.

## Calculation Steps
1. **Visuospatial/Executive (5 points):** Trail-making test (1 pt), cube copy (1 pt), clock drawing contour (1 pt), numbers (1 pt), hands (1 pt)
2. **Naming (3 points):** Name three animals (lion, rhinoceros, camel) — 1 point each
3. **Attention (6 points):** Forward digit span (1 pt), backward digit span (1 pt), serial 7 subtraction (3 pts), letter tapping (1 pt)
4. **Language (3 points):** Sentence repetition (2 pts), verbal fluency (≥11 words starting with F in 1 minute = 1 pt)
5. **Abstraction (2 points):** Similarity between train/bicycle and watch/ruler — 1 pt each
6. **Delayed Recall (5 points):** Recall 5 words after 5 minutes — 1 pt each
7. **Orientation (6 points):** Date, month, year, day, place, city — 1 pt each
8. **Education Adjustment:** Add 1 point if patient has ≤12 years of formal education
9. **Total Score:** Sum of all domain scores + education bonus (max 30)

## Interpretation
| Score Range | Interpretation |
|-------------|---------------|
| 26–30       | Normal cognition |
| 18–25       | Mild cognitive impairment |
| 10–17       | Moderate cognitive impairment |
| < 10        | Severe cognitive impairment |

## How to Run
bash
python "Montreal Cognitive Assessment MoCA/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Nasreddine ZS et al. The Montreal Cognitive Assessment, MoCA: a brief screening tool for mild cognitive impairment. J Am Geriatr Soc. 2005;53(4):695-699.
- MoCA Test Institute: https://www.mocatest.org/