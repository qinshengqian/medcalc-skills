---
name: Positive and Negative Syndrome Scale (PANSS) for Schizophrenia
description: A 30-item clinician-rated scale measuring positive symptoms (7 items), negative symptoms (7 items), and general psychopathology (16 items) in schizophrenia and other psychotic disorders. Each item is scored 1-7, yielding three subscale scores and a total score.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: positive_subscale_score
    type: integer
    description: Sum of P1-P7 items (range 7-49)
  - name: negative_subscale_score
    type: integer
    description: Sum of N1-N7 items (range 7-49)
  - name: general_psychopathology_score
    type: integer
    description: Sum of G1-G16 items (range 16-112)
  - name: total_score
    type: integer
    description: Sum of all 30 items (range 30-210)
  - name: individual_items
    type: string
    description: Detailed breakdown of each item rating with clinical justification
  - name: composite_index
    type: integer
    description: Positive minus Negative subscale difference, indicating symptom profile type
---

# Positive and Negative Syndrome Scale (PANSS) for Schizophrenia

## Description
The PANSS is a 30-item, semi-structured clinical interview rating scale designed to measure the severity of symptoms in schizophrenia and other psychotic disorders. It is widely used in clinical trials and practice to assess treatment response. While developed for schizophrenia, it is also applied to assess psychotic symptoms in bipolar disorder and other conditions.

## Clinical Use Case
The PANSS is used when a comprehensive, standardized assessment of psychotic symptom severity is needed. It is particularly useful for:
- Establishing baseline symptom severity before treatment
- Monitoring treatment response over time
- Characterizing whether psychosis is primarily positive-symptom dominant, negative-symptom dominant, or mixed
- Differentiating mood-congruent vs mood-incongruent psychotic features

## Scale Structure
Each of the 30 items is rated on a 7-point scale:
- 1 = Absent
- 2 = Minimal
- 3 = Mild
- 4 = Moderate
- 5 = Moderate-Severe
- 6 = Severe
- 7 = Extreme

### Positive Scale (P1-P7)
| Item | Name | Description |
|------|------|------------|
| P1 | Delusions | Beliefs based on incorrect inference |
| P2 | Conceptual Disorganization | Disorganized thought process |
| P3 | Hallucinatory Behavior | Verbal report or behavior indicating perceptions without stimulus |
| P4 | Excitement | Hyperactivity with heightened affective responsiveness |
| P5 | Grandiosity | Exaggerated self-opinion and convictions |
| P6 | Suspiciousness/Persecution | Unrealistic or exaggerated ideas of persecution |
| P7 | Hostility | Verbal and nonverbal expressions of animosity |

### Negative Scale (N1-N7)
| Item | Name | Description |
|------|------|------------|
| N1 | Blunted Affect | Diminished emotional responsiveness |
| N2 | Emotional Withdrawal | Lack of interest in and engagement with others |
| N3 | Poor Rapport | Lack of interpersonal empathy and openness |
| N4 | Passive/Apathetic Social Withdrawal | Diminished interest in social interactions |
| N5 | Difficulty in Abstract Thinking | Impairment in using abstract-symbolic thinking |
| N6 | Lack of Spontaneity and Flow of Conversation | Diminished fluidity and productivity of speech |
| N7 | Stereotyped Thinking | Decreased flexibility of thinking |

### General Psychopathology Scale (G1-G16)
| Item | Name | Description |
|------|------|------------|
| G1 | Somatic Concern | Physical complaints |
| G2 | Anxiety | Subjective experience of nervousness |
| G3 | Guilt Feelings | Sense of remorse or self-blame |
| G4 | Tension | Overt physical signs of fear and anxiety |
| G5 | Mannerisms and Posturing | Unusual motor behavior |
| G6 | Depression | Feelings of sadness and discouragement |
| G7 | Motor Retardation | Reduction in motor activity |
| G8 | Uncooperativeness | Active resistance to examination |
| G9 | Unusual Thought Content | Thinking characterized by strange or bizarre content |
| G10 | Disorientation | Confusion about person, place, or time |
| G11 | Poor Attention | Reduced ability to focus |
| G12 | Lack of Judgment and Insight | Impaired awareness of illness |
| G13 | Disturbance of Volition | Impaired willpower and motivation |
| G14 | Poor Impulse Control | Disinhibition and poor regulation of impulses |
| G15 | Preoccupation | Excessive focus on internally generated thoughts |
| G16 | Active Social Avoidance | Diminished social engagement due to fear or hostility |

## Calculation Steps
1. Query EHR for psychiatric examination reports, admission records, and clinical notes for the patient
2. Extract clinical descriptions relevant to each PANSS item from documented findings
3. Rate each of the 30 items on a 1-7 scale based on clinical evidence
4. Sum P1-P7 for Positive subscale (range 7-49)
5. Sum N1-N7 for Negative subscale (range 7-49)
6. Sum G1-G16 for General Psychopathology subscale (range 16-112)
7. Calculate Total Score (range 30-210)
8. Calculate Composite Index (Positive - Negative)

## Interpretation

### Total Score Interpretation
| Score Range | Severity |
|-------------|----------|
| 30-58 | Mild |
| 58-75 | Moderate |
| 76-105 | Marked |
| 106-210 | Severe |

### Subscale Interpretation
- **Positive subscale > Negative subscale**: Positive-dominant psychosis (more typical in acute mania with psychotic features, acute psychosis)
- **Negative subscale > Positive subscale**: Negative-dominant picture (more typical in chronic schizophrenia, deficit states)
- **Composite Index** (P - N): Positive value indicates positive-symptom dominant profile

### Mood-Congruent vs Mood-Incongruent Assessment
When using PANSS in mood disorders, note whether delusions and hallucinations are mood-congruent (consistent with the dominant mood state) or mood-incongruent, as this has diagnostic and prognostic significance.

## References
1. Kay SR, Fiszbein A, Opler LA. The Positive and Negative Syndrome Scale (PANSS) for schizophrenia. Schizophr Bull. 1987;13(2):261-276.
2. Kay SR, Opler LA, Lindenmayer JP. The Positive and Negative Syndrome Scale (PANSS): rationale and standardisation. Br J Psychiatry Suppl. 1989;(7):59-67.
3. Opler LA, Yang J, Ramirez P, et al. The PANSS and its derivatives in clinical trials of antipsychotics. Expert Rev Neurother. 2023.

## How to Run
bash
python "Positive and Negative Syndrome Scale (PANSS) for Schizophrenia/scripts/main.py" --patient_id <PATIENT_ID>
