---
name: Montgomery-Asberg Depression Rating Scale (MADRS)
description: Clinician-rated 10-item scale measuring severity of depressive symptoms including apparent sadness, reported sadness, inner tension, reduced sleep, reduced appetite, concentration difficulties, lassitude, inability to feel, pessimistic thoughts, and suicidal thoughts. Each item is scored 0-6 with a total range of 0-60.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: apparent_sadness
    type: integer
    description: Score for observed sadness during interview (0-6)
  - name: reported_sadness
    type: integer
    description: Score for patient-reported depressed mood (0-6)
  - name: inner_tension
    type: integer
    description: Score for feelings of unease, anxiety, or inner turmoil (0-6)
  - name: reduced_sleep
    type: integer
    description: Score for reduction in sleep duration or quality (0-6)
  - name: reduced_appetite
    type: integer
    description: Score for reduction in appetite (0-6)
  - name: concentration_difficulties
    type: integer
    description: Score for difficulties in concentration and attention (0-6)
  - name: lassitude
    type: integer
    description: Score for reduction in energy level and initiative (0-6)
  - name: inability_to_feel
    type: integer
    description: Score for loss of ability to experience pleasure or emotional responsiveness (0-6)
  - name: pessimistic_thoughts
    type: integer
    description: Score for thoughts of guilt, worthlessness, or hopelessness (0-6)
  - name: suicidal_thoughts
    type: integer
    description: Score for thoughts of death or suicide (0-6)
  - name: total_score
    type: integer
    description: Sum of all 10 item scores (0-60)
  - name: severity
    type: string
    description: Severity category based on total score
---

# Montgomery-Asberg Depression Rating Scale (MADRS)

## Description
The Montgomery-Asberg Depression Rating Scale (MADRS) is a clinician-rated, 10-item questionnaire used to assess the severity of depressive episodes in patients with mood disorders. It was developed to be particularly sensitive to changes in depressive symptoms during treatment, making it valuable for both initial assessment and ongoing monitoring.

Each of the 10 items is scored on a 7-point scale (0-6), where:
- 0 = No abnormality / symptom absent
- 2 = Mild / occasional symptoms
- 4 = Moderate / clearly present symptoms
- 6 = Severe / pervasive symptoms

Odd values (1, 3, 5) represent intermediate levels.

Total score range: 0-60

## Clinical Use Case
The MADRS is used when:
- A clinician needs to establish a baseline severity rating for depression
- Tracking treatment response over time with a sensitive, clinician-rated measure
- Complementing patient self-report measures (e.g., PHQ-9) with objective clinician observation
- Assessing depressive symptom burden in patients with comorbid anxiety

## Calculation Steps

### Data Collection
1. Query the EHR for the patient's psychiatric examination reports, diagnostic records, and clinical findings
2. Extract symptom descriptions related to each of the 10 MADRS items
3. Cross-reference with prior screening results (PHQ-9, GAD-7) when available

### Item Scoring (0-6 scale each)
1. **Apparent Sadness**: Rate based on observed appearance, facial expression, and demeanor during interview
2. **Reported Sadness**: Rate based on patient's verbal report of depressed mood, severity, and persistence
3. **Inner Tension**: Rate based on reports of unease, anxiety, worry, and inner distress
4. **Reduced Sleep**: Rate based on reported difficulty falling asleep, staying asleep, or early awakening
5. **Reduced Appetite**: Rate based on reported decrease in appetite or food intake
6. **Concentration Difficulties**: Rate based on reported difficulty focusing, making decisions, or functional impairment
7. **Lassitude**: Rate based on reported reduction in energy, initiative, and motivation
8. **Inability to Feel**: Rate based on reported loss of pleasure, interest, or emotional responsiveness
9. **Pessimistic Thoughts**: Rate based on reports of guilt, worthlessness, hopelessness, or negative expectations
10. **Suicidal Thoughts**: Rate based on reported thoughts of death, wishing to be dead, or suicidal ideation

### Total Score Calculation
Sum all 10 item scores to obtain total (range 0-60)

## Interpretation

| Total Score | Severity |
|-------------|----------|
| 0-6         | Normal / No depression |
| 7-19        | Mild depression |
| 20-34       | Moderate depression |
| 35-60       | Severe depression |

### Key Item Considerations
- **Suicidal Thoughts** score ≥3 warrants immediate safety evaluation
- **Pessimistic Thoughts** combined with high **Suicidal Thoughts** indicates elevated risk
- **Inner Tension** scores may reflect comorbid anxiety and should be correlated with GAD-7 results

## References
1. Montgomery SA, Asberg M. A new depression scale designed to be sensitive to change. Br J Psychiatry. 1979;134:382-389.
2. Muller MJ, et al. The Mannheim Craving Scale: a new expert rating scale for the assessment of opiate craving. Pharmacopsychiatry. 2003;36:71-77.
3. American Psychiatric Association. Practice Guideline for the Treatment of Patients With Major Depressive Disorder, 3rd Edition. 2010.

## How to Run
To execute this skill for a specific patient:

bash
python Montgomery-Asberg Depression Rating Scale (MADRS)/scripts/main.py --patient_id <PATIENT_ID>


Example:
bash
python Montgomery-Asberg Depression Rating Scale (MADRS)/scripts/main.py --patient_id P000833_f3894778
