---
name: Altman Self-Rating Mania Scale (ASRM)
description: A 5-item self-report scale assessing core manic symptoms (sleep, mood, energy, activity, speech) over the past week to screen for mania.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to retrieve clinical data from the EHR
outputs:
  - name: sleep_score
    type: integer
    description: Self-rated sleep item score (1-5), higher = less sleep needed
  - name: mood_score
    type: integer
    description: Self-rated mood item score (1-5), higher = more elevated
  - name: energy_score
    type: integer
    description: Self-rated energy item score (1-5), higher = more energy
  - name: activity_score
    type: integer
    description: Self-rated activity item score (1-5), higher = more active
  - name: speech_score
    type: integer
    description: Self-rated speech item score (1-5), higher = more talkative/pressured
  - name: total_score
    type: integer
    description: Sum of all 5 items (range 5-25)
  - name: interpretation
    type: string
    description: Clinical interpretation of the total score
---

# Altman Self-Rating Mania Scale (ASRM)

## Description
The Altman Self-Rating Mania Scale (ASRM) is a validated 5-item self-report instrument designed to screen for manic symptoms. It assesses five core domains of mania over the past week: sleep, mood, energy, activity, and speech. Each item is scored from 1 to 5, yielding a total score range of 5 to 25.

## Clinical Use Case
The ASRM is used to:
- Quickly screen for manic features in patients presenting with elevated mood or agitation
- Monitor symptom changes over time in bipolar disorder
- Complement clinician-rated assessments (e.g., Young Mania Rating Scale)
- Determine if further formal severity staging is warranted

## Calculation Steps
Each of the 5 items is scored 1-5 by the patient:

### Item 1: Sleep
1. No change from usual or sleeping more than usual
2. Sleeping up to 1 hour less than usual
3. Sleeping up to 2 hours less than usual
4. Sleeping up to 3 hours less than usual
5. Sleeping much less than usual (needing only 2-3 hours of sleep)

### Item 2: Mood
1. No change from usual or less cheerful
2. Mildly more cheerful than usual
3. Moderately more cheerful or happier than usual
4. Very cheerful or happier than ever before
5. Extremely cheerful or happier than ever, extremely high/elated

### Item 3: Energy
1. No change from usual or less energetic
2. Mildly more energetic than usual
3. Moderately more energetic than usual
4. Very energetic or more energetic than ever
5. Full of energy, never tired, always on the go

### Item 4: Activity
1. No change from usual or less active
2. Mildly more active than usual
3. Moderately more active than usual
4. Very active or more active than ever
5. Extremely active, cannot sit still, constantly moving

### Item 5: Speech
1. No change from usual or less talkative
2. Mildly more talkative than usual
3. Moderately more talkative than usual
4. Very talkative or talking more than ever
5. Pressured speech, talking constantly, cannot be interrupted

**Total Score** = Sum of all 5 items (range: 5-25)

## Interpretation
- **Total Score 5**: No manic symptoms
- **Total Score 6-10**: Mild manic features; suggests possible hypomania; further evaluation recommended
- **Total Score 11-15**: Moderate manic features; consistent with hypomania or mild mania; clinical evaluation warranted
- **Total Score 16-20**: Marked manic features; strongly suggestive of mania; urgent clinical assessment needed
- **Total Score 21-25**: Severe manic features; consistent with severe mania; immediate clinical intervention likely needed

A cutoff of ≥6 is commonly used to screen for mania (sensitivity ~85%, specificity ~87%).

## How to Run
bash
python "Altman Self-Rating Mania Scale (ASRM)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Altman EG, Hedeker D, Peterson JL, Davis JM. The Altman Self-Rating Mania Scale. Biological Psychiatry. 1997;42(10):948-955.
- Altman EG, Hedeker D, Peterson JL, Davis JM. A comparative evaluation of three rating scales for acute mania. Biological Psychiatry. 2001;50(7):468-475.