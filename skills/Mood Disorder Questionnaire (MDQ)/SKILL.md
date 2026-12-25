---
name: Mood Disorder Questionnaire (MDQ)
description: A 15-item self-report screening instrument for bipolar spectrum disorders in adults, assessing lifetime history of manic/hypomanic symptoms, symptom co-occurrence, and functional impairment.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: mdq_positive
    type: boolean
    description: Whether the MDQ screen is positive for bipolar disorder
  - name: num_positive_symptoms
    type: integer
    description: Number of positive symptom endorsements out of 13 items (1-13)
  - name: symptom_co_occurrence
    type: boolean
    description: Whether multiple symptoms occurred during the same period (item 14)
  - name: functional_impairment
    type: string
    description: Degree of functional impairment reported (item 15): No problem, Minor problem, Moderate problem, Serious problem
---

# Mood Disorder Questionnaire (MDQ)

## Description
The Mood Disorder Questionnaire (MDQ) is a 15-item self-report screening instrument developed by Robert M.A. Hirschfeld and colleagues to screen for bipolar spectrum disorders (Bipolar I, Bipolar II, and Bipolar NOS) in adults. It includes 13 yes/no questions about lifetime manic/hypomanic symptoms based on DSM-IV criteria, plus two additional questions assessing symptom co-occurrence and functional impairment.

## Clinical Use Case
The MDQ is used as an efficient screening tool in emergency department and outpatient settings when a patient presents with symptoms suggestive of bipolar disorder (e.g., mood lability, episodic hyperactivity, grandiosity, decreased need for sleep). It is most validated for detecting Bipolar I disorder. A positive screen should always be followed by a comprehensive clinical assessment; the MDQ is not diagnostic on its own.

## Calculation Steps
1. **Items 1–13**: Each item asks about a lifetime occurrence of a specific manic/hypomanic symptom (e.g., feeling hyper, irritability, increased confidence, decreased need for sleep, pressured speech, racing thoughts, distractibility, increased energy, increased activity, increased sociability, increased sexual interest, risky behavior, excessive spending). Score 1 point for each "Yes" response.
2. **Item 14**: Asks whether several of the endorsed symptoms occurred during the same period of time. Score as "Yes" or "No."
3. **Item 15**: Asks about the degree of functional impairment caused by these symptoms (No problem / Minor problem / Moderate problem / Serious problem).
4. **Scoring**: The MDQ is positive if ALL three criteria are met:
   - ≥7 "Yes" responses on items 1–13
   - "Yes" on item 14 (symptom co-occurrence)
   - "Moderate problem" or "Serious problem" on item 15 (functional impairment)

## Interpretation
- **Positive MDQ screen**: Suggests a lifetime history consistent with bipolar spectrum disorder; warrants comprehensive diagnostic evaluation including structured clinical interview.
- **Negative MDQ screen**: Does not rule out bipolar disorder, especially Bipolar II or Bipolar NOS, for which the MDQ has lower sensitivity. Clinical judgment should prevail.

## References
- Hirschfeld RMA, Williams JBW, Spitzer RL, et al. Development and validation of a screening instrument for bipolar spectrum disorder: the Mood Disorder Questionnaire. Am J Psychiatry. 2000;157(11):1873-1875.
- Wang HR, Woo YS, Ahn HS, et al. The validity of the Mood Disorder Questionnaire for screening bipolar disorder: a meta-analysis. Depress Anxiety. 2015;32(7):527-538.
- Zimmerman M, Galione JN. Screening for bipolar disorder with the Mood Disorders Questionnaire: a review. Harv Rev Psychiatry. 2011;19(5):219-228.

## How to Run
bash
python "Mood Disorder Questionnaire (MDQ)/scripts/main.py" --patient_id <PATIENT_ID>
