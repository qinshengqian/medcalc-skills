---
name: Abbreviated Mental Test (AMT-10)
description: A 10-item cognitive screening tool to detect cognitive impairment, particularly in elderly patients. Each correct answer scores 1 point, with a maximum score of 10.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: amt10_score
    type: integer
    description: Total AMT-10 score (0-10)
  - name: interpretation
    type: string
    description: Clinical interpretation of the score
---

# Abbreviated Mental Test (AMT-10)

## Description
The Abbreviated Mental Test (AMT-10) is a rapid, bedside cognitive screening tool consisting of 10 questions. It was developed by Hodkinson in 1972 for use with elderly patients to quickly assess cognitive function. Each question scores 1 point for a correct answer, yielding a total score from 0 to 10.

## Clinical Use Case
The AMT-10 is used to:
- Screen for cognitive impairment in elderly hospitalized patients
- Establish a baseline cognitive status
- Monitor changes in cognition over time (e.g., detecting delirium)
- Determine whether a patient's self-report can be trusted for clinical assessment

It is particularly useful in postoperative, acutely ill, or elderly patients where cognitive impairment may affect clinical decision-making.

## The 10 Questions
1. **Age**: How old are you?
2. **Time**: What is the time (to the nearest hour)?
3. **Address recall**: Give an address (e.g., "42 West Street"), ask patient to remember and recall it at the end of the test.
4. **Year**: What year is it?
5. **Place**: Where are we now? (Recognize the place/hospital)
6. **Person recognition**: Can you recognize two persons (e.g., doctor, nurse)?
7. **Date of birth**: What is your date of birth?
8. **WW1 year**: When did the First World War start? (1914)
9. **Monarch/President**: Who is the current monarch/president?
10. **Count backwards**: Count backwards from 20 to 1.

## Scoring
- Each correct answer = 1 point
- Maximum score = 10
- **8-10**: Normal cognition (no impairment)
- **6-7**: Borderline / possible cognitive impairment – further assessment recommended
- **0-5**: Likely cognitive impairment – detailed evaluation warranted

## Interpretation
A score of 8 or above is generally considered normal. Scores below 8 suggest cognitive impairment and warrant further evaluation. In the context of acute illness (e.g., postoperative delirium), low scores indicate the need to:
- Not rely solely on patient self-report for symptoms (e.g., pain)
- Use alternative assessment methods (behavioral observation, proxy reporting)
- Investigate and manage reversible causes of delirium
- Monitor cognitive status serially for improvement or deterioration

## How to Run
bash
python Abbreviated Mental Test (AMT-10)/scripts/main.py --patient_id <PATIENT_ID>


The script will:
1. Query the EHR database for the patient's cognitive assessment data from examination reports and admission records
2. Extract findings relevant to each of the 10 AMT-10 items
3. Score each item based on documented clinical observations
4. Calculate the total score and provide clinical interpretation

## References
- Hodkinson HM. Evaluation of a mental test score for assessment of mental impairment in the elderly. Age Ageing. 1972;1(4):233-238.
- Qureshi KN, Hodkinson HM. Evaluation of a ten-question mental test in the institutionalized elderly. Age Ageing. 1974;3(3):152-157.
