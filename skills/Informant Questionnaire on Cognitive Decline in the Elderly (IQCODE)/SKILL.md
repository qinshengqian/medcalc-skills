---
name: Informant Questionnaire on Cognitive Decline in the Elderly (IQCODE)
description: >
  A 16-item informant-based questionnaire that assesses cognitive decline over the
  past 10 years by comparing current function to prior ability. Used to screen for
  dementia and to distinguish delirium alone from delirium superimposed on dementia.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR
outputs:
  - name: iqcode_mean
    type: float
    description: Mean IQCODE score across 16 items (1–5 scale; higher = more decline)
  - name: items
    type: object
    description: Individual item ratings and justifications
  - name: interpretation
    type: string
    description: Clinical interpretation of the mean score
---

# Informant Questionnaire on Cognitive Decline in the Elderly (IQCODE)

## Description
The IQCODE is a 16-item questionnaire completed by an informant (typically a family
member or close friend) who has known the patient for at least 10 years. Each item
asks the informant to compare the patient's current cognitive or functional ability
to their ability 10 years ago, using a 5-point Likert scale:

| Rating | Meaning           |
|--------|-------------------|
| 1      | Much improved     |
| 2      | A bit improved    |
| 3      | Not much change   |
| 4      | A bit worse       |
| 5      | Much worse        |

The mean score is calculated by dividing the sum of all item ratings by the number
of completed items (maximum 16).

## Clinical Use Case
- Screening for cognitive decline / dementia in older adults
- Establishing pre-morbid cognitive baseline when delirium is present
- Distinguishing **delirium alone** from **delirium superimposed on dementia (DSD)**
- Informing prognosis, discharge planning, and level-of-care decisions

## Calculation Steps
1. Query the EHR for collateral/informant history regarding cognitive and functional
   changes (admission_record.document_content, examination_report.medical_history, etc.).
2. Map documented informant observations to each of the 16 IQCODE items:
   1. Remembering things about family and friends
   2. Remembering things that happened recently
   3. Recalling conversations a few days earlier
   4. Remembering the day and date
   5. Remembering where things are usually kept
   6. Remembering where to find things moved to a different place
   7. Knowing how to work familiar machines around the house
   8. Learning to use a new machine around the house
   9. Learning new things in general
   10. Following a story in a book or on TV
   11. Making decisions on everyday matters
   12. Handling money for shopping
   13. Handling financial matters (pension, banking)
   14. Handling everyday arithmetic problems
   15. Using the telephone
   16. Finding their way around familiar streets
3. Assign each item a rating (1–5) based on documented evidence.
4. If no documentation exists for an item, default to 3 (not much change).
5. Sum all ratings and divide by 16 to obtain the mean IQCODE score.

## Interpretation
| Mean Score | Interpretation                                      |
|------------|-----------------------------------------------------|
| 3.0 – 3.30 | No significant cognitive decline (normal range)     |
| 3.31 – 3.50 | Possible mild cognitive decline                    |
| 3.51 – 4.00 | Probable cognitive impairment / mild dementia      |
| > 4.00     | Significant cognitive decline; dementia likely      |

A score ≥ 3.31 (short version) or ≥ 3.34 (long version) is commonly used as the
cutoff for cognitive impairment. Higher scores indicate more severe decline.

In the context of acute delirium, an elevated IQCODE confirms a pre-existing
cognitive impairment and supports the diagnosis of **delirium superimposed on
dementia (DSD)**, which carries worse prognosis and requires tailored management.

## How to Run
bash
python "Informant Questionnaire on Cognitive Decline in the Elderly (IQCODE)/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Jorm AF. A short form of the Informant Questionnaire on Cognitive Decline in
   the Elderly (IQCODE): development and cross-validation. Psychol Med. 1994;24(1):145-53.
2. Jorm AF, Jacomb PA. The Informant Questionnaire on Cognitive Decline in the
   Elderly (IQCODE): socio-demographic correlates, reliability, validity and some
   norms. Psychol Med. 1989;19(4):1015-22.
3. Harrison JK, et al. Informant Questionnaire on Cognitive Decline in the Elderly
   (IQCODE) for the diagnosis of dementia within a general practice (primary care)
   setting. Cochrane Database Syst Rev. 2015.
