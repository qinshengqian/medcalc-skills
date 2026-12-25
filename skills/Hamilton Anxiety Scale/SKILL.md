---
name: Hamilton Anxiety Scale
description: Clinician-rated scale measuring severity of anxiety symptoms across 14 items (psychic and somatic), used to guide treatment planning.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: total_score
    type: integer
    description: Total HAM-A score (0-56)
  - name: psychic_anxiety_score
    type: integer
    description: Sum of items 1-6 (psychic anxiety subscale, 0-24)
  - name: somatic_anxiety_score
    type: integer
    description: Sum of items 7-14 (somatic anxiety subscale, 0-32)
  - name: severity
    type: string
    description: Anxiety severity classification based on total score
---

# Hamilton Anxiety Scale (HAM-A)

## Description
The Hamilton Anxiety Rating Scale (HAM-A) is a widely used clinician-rated instrument for measuring the severity of anxiety symptoms. It consists of 14 items, each scored on a 0-4 scale, divided into two subscales: psychic anxiety (items 1-6) and somatic anxiety (items 7-14).

## Clinical Use Case
The HAM-A is indicated when a patient has screened positive for anxiety (e.g., on GAD-7 ≥ 10) and the clinician needs a structured, systematic evaluation to:
- Quantify anxiety severity with a clinician-rated instrument
- Differentiate psychic vs somatic anxiety symptom burden
- Guide treatment intensity decisions
- Establish a baseline for monitoring treatment response

## Calculation Steps
Each of the 14 items is scored from 0 to 4:
- 0 = Not present
- 1 = Mild
- 2 = Moderate
- 3 = Severe
- 4 = Very severe / Incapacitating

**Psychic Anxiety (Items 1-6):**
1. Anxious mood – worries, anticipation of the worst, fearful anticipation, irritability
2. Tension – feelings of tension, fatigability, startle response, moved to tears easily, trembling, feelings of restlessness, inability to relax
3. Fears – of dark, of strangers, of being left alone, of animals, of traffic, of crowds
4. Insomnia – difficulty in falling asleep, broken sleep, unsatisfying sleep and fatigue on waking, dreams, nightmares, night terrors
5. Cognitive – difficulty in concentration, poor memory
6. Depressed mood – loss of interest, lack of pleasure in hobbies, depression, early waking, diurnal swing

**Somatic Anxiety (Items 7-14):**
7. Muscular – pains and aches, twitching, stiffness, myoclonic jerks, grinding of teeth, unsteady voice, increased muscular tone
8. Sensory – tinnitus, blurring of vision, hot and cold flushes, feelings of weakness, pricking sensation
9. Cardiovascular – tachycardia, palpitations, pain in chest, throbbing of vessels, fainting feelings, missing beat
10. Respiratory – pressure or constriction in chest, choking feelings, sighing respiration, dyspnea
11. Gastrointestinal – difficulty in swallowing, wind, abdominal pain, burning sensations, abdominal fullness, nausea, vomiting, borborygmi, looseness of bowels, loss of weight, constipation
12. Genitourinary – frequency of micturition, urgency of micturition, amenorrhea, menorrhagia, development of frigidity, premature ejaculation, loss of libido, impotence
13. Autonomic – dry mouth, flushing, pallor, tendency to sweat, giddiness, tension headache, raising of hair
14. Behavior at interview – fidgeting, restlessness or pacing, tremor of hands, furrowed brow, strained face, sighing or rapid respiration, facial pallor, swallowing, etc.

**Scoring:**
- Psychic anxiety subscale = Sum of items 1-6 (range 0-24)
- Somatic anxiety subscale = Sum of items 7-14 (range 0-32)
- Total score = Sum of all 14 items (range 0-56)

## Interpretation
| Total Score | Severity |
|-------------|----------|
| 0-17 | Mild anxiety |
| 18-24 | Mild-to-moderate anxiety |
| 25-30 | Moderate-to-severe anxiety |
| 31-56 | Severe anxiety |

A score ≥ 14 is generally considered the threshold for clinically significant anxiety requiring treatment.

## How to Run
bash
python "Hamilton Anxiety Scale/scripts/main.py" --patient_id <PATIENT_ID>



## References
1. Hamilton M. The assessment of anxiety states by rating. Br J Med Psychol. 1959;32:50-55.
2. Bandelow B, et al. The treatment of generalized anxiety disorder. Dtsch Arztebl Int. 2017;114(11):179-186.