---
name: Young Mania Rating Scale (YMRS)
description: A clinician-rated 11-item scale used to assess the severity of manic symptoms in patients with bipolar disorder. Items are scored on varying scales (0-4 or 0-8) based on patient self-report and clinician observation.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: total_score
    type: integer
    description: Total YMRS score (0-60), with higher scores indicating more severe mania
  - name: severity_category
    type: string
    description: Severity classification based on total score (Remission/Minimal, Mild, Moderate, Marked, Severe)
---

# Young Mania Rating Scale (YMRS)

## Description
The Young Mania Rating Scale (YMRS) is an 11-item clinician-rated instrument designed to assess the severity of manic symptoms in patients diagnosed with bipolar disorder. It is the most widely used rating scale for mania in clinical trials and practice. The scale combines patient-reported subjective information (Items 1-4) with clinician-observed behavioral assessment (Items 5-11).

## Clinical Use Case
The YMRS is used to:
- Establish baseline severity of manic symptoms at admission
- Track treatment response over time
- Guide pharmacologic intervention intensity
- Support clinical decision-making regarding safety precautions and level of care

It is particularly indicated for patients presenting with elevated mood, hyperactivity, pressured speech, decreased sleep need, and psychotic features suggestive of a manic episode.

## Calculation Steps

### Item Scoring Guide

| Item | Description | Scale | Source |
|------|-------------|-------|--------|
| 1 | Elevated Mood | 0-4 | Subjective |
| 2 | Increased Motor Activity/Energy | 0-4 | Subjective |
| 3 | Sexual Interest | 0-4 | Subjective |
| 4 | Sleep | 0-4 | Subjective |
| 5 | Irritability | 0-8 | Observation |
| 6 | Speech (Rate and Amount) | 0-8 | Observation |
| 7 | Language-Thought Disorder | 0-8 | Observation |
| 8 | Content | 0-8 | Observation |
| 9 | Disruptive-Aggressive Behavior | 0-8 | Observation |
| 10 | Appearance | 0-4 | Observation |
| 11 | Insight | 0-4 | Observation |

### Detailed Item Scoring

**Item 1: Elevated Mood (0-4)**
- 0: Absent
- 1: Mildly or possibly increased
- 2: Definite subjective elevation
- 3: Elevated; inappropriate to content; humorous
- 4: Euphoric; inappropriate to content; singing/humming

**Item 2: Increased Motor Activity/Energy (0-4)**
- 0: Absent
- 1: Subjectively increased
- 2: Animated; gestures increased
- 3: Excessive energy; hyperactive at times; restless
- 4: Motor excitement; continuous hyperactivity

**Item 3: Sexual Interest (0-4)**
- 0: Normal; not increased
- 1: Mildly or possibly increased
- 2: Definite subjective increase
- 3: Frequent; spontaneously reports sexual interest
- 4: Overt sexual acts

**Item 4: Sleep (0-4)**
- 0: Reports no decrease in sleep
- 1: Sleeping less than normal amount by up to 1 hour
- 2: Sleeping less than normal amount by more than 1 hour
- 3: Reports decreased need for sleep
- 4: Denies need for sleep

**Item 5: Irritability (0-8)**
- 0: Absent
- 2: Irritable at times
- 4: Frequently irritable
- 6: Irritable throughout interview; briefly calms
- 8: Hostile; uncooperative; interview impossible

**Item 6: Speech (Rate and Amount) (0-8)**
- 0: No increase
- 2: Feels talkative
- 4: Increased rate or amount at times
- 6: Push; consistently increased rate and amount; difficult to interrupt
- 8: Pressured; cannot be interrupted

**Item 7: Language-Thought Disorder (0-8)**
- 0: None
- 2: Circumstantial; mild distractibility
- 4: Loss of goal; tangentiality; distractible
- 6: Flight of ideas; tangentiality; difficult to follow
- 8: Incoherent; communication impossible

**Item 8: Content (0-8)**
- 0: Normal
- 2: Questionable plans; new interests
- 4: Special projects; overinvolved
- 6: Grandiose or paranoid ideas
- 8: Delusions; hallucinations

**Item 9: Disruptive-Aggressive Behavior (0-8)**
- 0: Absent
- 2: Sarcastic; loud
- 4: Demanding; intrusive
- 6: Threatening; disruptive
- 8: Assaultive; destructive

**Item 10: Appearance (0-4)**
- 0: Appropriate grooming
- 1: Minimally unkempt
- 2: Poorly groomed; moderately disheveled
- 3: Disheveled; inadequately dressed
- 4: Extremely unkempt; decorated or bizarrely dressed

**Item 11: Insight (0-4)**
- 0: Present; admits illness
- 1: Admits possible change in behavior
- 2: Admits behavior change but denies illness
- 3: Admits possible change in behavior but denies illness
- 4: Denies any behavior change

### Total Score Interpretation
- **0-12**: Remission / Minimal symptoms
- **13-19**: Mild mania
- **20-25**: Moderate mania
- **26-37**: Marked mania
- **38-60**: Severe mania

### Data Extraction Logic
The script extracts clinical data from the EHR by:
1. Querying `examination_report` for psychiatric assessment findings
2. Querying `diagnostic_record` for diagnosis confirmation
3. Querying `vital_signs` for physiological data
4. Parsing clinical text to score each YMRS item based on documented findings

### Text-Based Scoring Keywords
Each item is scored by searching for keywords and phrases in clinical documentation:
- **Elevated Mood**: "elevated mood", "euphori", "expansive", "labile affect"
- **Motor Activity**: "pacing", "restless", "hyperactive", "continuously active"
- **Sexual Interest**: "sexual", "libido", "hypersexuality"
- **Sleep**: "sleep", "insomnia", "decreased need for sleep", "minimal sleep"
- **Irritability**: "irritable", "hostile", "aggressive"
- **Speech**: "pressured", "rapid speech", "loud speech", "talkative"
- **Language-Thought**: "flight of ideas", "tangential", "loose association"
- **Content**: "delusion", "hallucination", "grandiose", "paranoid"
- **Disruptive-Aggressive**: "intrusive", "demanding", "threatening", "assaultive"
- **Appearance**: "unkempt", "disheveled", "grooming"
- **Insight**: "insight", "judgment", "denies illness"

## Interpretation
- **Remission (≤12)**: Symptoms minimal; consistent with euthymia; maintenance therapy only
- **Mild mania (13-19)**: May warrant adjustment of maintenance therapy; outpatient management may suffice
- **Moderate mania (20-25)**: Likely requires acute pharmacologic intervention; consider hospitalization
- **Marked mania (26-37)**: Requires aggressive pharmacologic intervention and close monitoring; inpatient care recommended
- **Severe mania (38-60)**: Immediate and aggressive pharmacologic intervention; antipsychotic + mood stabilizer indicated; safety precautions essential; involuntary hold may be appropriate

## References
1. Young RC, Biggs JT, Ziegler VE, Meyer DA. A rating scale for mania: reliability, validity and sensitivity. Br J Psychiatry. 1978;133:429-435.
2. MDCalc - Young Mania Rating Scale (YMRS)
3. American Psychiatric Association Practice Guidelines for Bipolar Disorder

## How to Run
bash
python "Young Mania Rating Scale/scripts/main.py" --patient_id <PATIENT_ID>
