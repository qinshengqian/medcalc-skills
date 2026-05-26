---
name: DSM-5 Criteria for Bipolar Disorder
description: Systematically evaluates DSM-5 diagnostic criteria for a manic episode to confirm Bipolar I Disorder diagnosis
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR database
outputs:
  - name: criterion_A_met
    type: boolean
    description: Whether Criterion A is met (distinct period of abnormally elevated/irritable mood AND increased energy/activity for ≥1 week, or any duration if hospitalized)
  - name: criterion_A_mood_type
    type: string
    description: Type of mood disturbance (elevated, expansive, irritable, or combination)
  - name: criterion_A_duration_days
    type: integer
    description: Duration of the mood episode in days
  - name: criterion_B_symptoms
    type: object
    description: Individual symptom presence and total count for Criterion B
  - name: criterion_B_count
    type: integer
    description: Number of Criterion B symptoms present
  - name: criterion_B_threshold_met
    type: boolean
    description: Whether ≥3 symptoms present (if elevated mood) or ≥4 symptoms (if only irritable mood)
  - name: criterion_C_met
    type: boolean
    description: Whether Criterion C is met (marked impairment in functioning, hospitalization, or psychotic features)
  - name: criterion_C_evidence
    type: string
    description: Specific evidence of functional impairment, hospitalization, or psychotic features
  - name: criterion_D_met
    type: boolean
    description: Whether Criterion D is satisfied (episode not attributable to substance use or medical condition)
  - name: all_criteria_met
    type: boolean
    description: Whether all DSM-5 criteria for a manic episode are satisfied
  - name: episode_specifier
    type: string
    description: Episode severity and features specifier (e.g., with psychotic features)
  - name: diagnosis
    type: string
    description: Final diagnostic conclusion
---

# DSM-5 Criteria for Bipolar Disorder

## Description
This calculator systematically evaluates whether a patient's presentation meets DSM-5 diagnostic criteria for a manic episode, which is the defining feature of Bipolar I Disorder. It assesses each criterion (A through D) using clinical data retrieved from the EHR, including admission records, psychiatric examination reports, vital signs, and laboratory/toxicology results.

## Clinical Use Case
Use this tool when a patient presents with symptoms suggestive of mania (elevated/irritable mood, increased energy, decreased sleep need, pressured speech, grandiosity, etc.) and you need to formally verify whether the presentation meets full DSM-5 criteria for a manic episode. This is essential for establishing a Bipolar I Disorder diagnosis.

## Calculation Steps

### Criterion A: Core Mood and Energy Disturbance
A distinct period of abnormally and persistently elevated, expansive, or irritable mood AND abnormally and persistently increased goal-directed activity or energy, lasting ≥1 week (or any duration if hospitalization is necessary).
- Assess mood type: elevated, expansive, irritable, or combination
- Assess energy/activity: increased goal-directed activity or psychomotor activation
- Duration: ≥7 days (or any duration if hospitalized)

### Criterion B: Associated Symptoms (≥3 if elevated mood; ≥4 if only irritable mood)
During the mood disturbance and increased energy/activity, ≥3 (or ≥4 if mood is only irritable) of the following:
1. **Inflated self-esteem or grandiosity** – Delusional grandiosity counts
2. **Decreased need for sleep** – Feels rested after much less sleep than usual
3. **More talkative or pressured speech** – Difficult to interrupt
4. **Flight of ideas or racing thoughts** – Subjective or observed rapid thought progression
5. **Distractibility** – Attention easily drawn to irrelevant stimuli
6. **Increase in goal-directed activity** (social, occupational, academic, or sexual) OR **agitation** – Purposeless non-goal-directed activity
7. **Excessive involvement in risky activities** – Buying sprees, sexual indiscretions, risky investments, etc.

### Criterion C: Marked Impairment
The mood disturbance is sufficiently severe to cause marked impairment in social or occupational functioning, OR necessitates hospitalization, OR there are psychotic features.

### Criterion D: Not Attributable to Substances or Medical Condition
The episode is not attributable to the physiological effects of a substance (drug of abuse, medication, other treatment) or another medical condition.

### Episode Specifier
If all criteria met, specify:
- Severity: mild, moderate, severe
- With psychotic features: mood-congruent or mood-incongruent
- In partial/full remission (for subsequent episodes)

## Interpretation
- **All criteria met**: Diagnosis of Bipolar I Disorder, current episode manic, can be assigned
- **Criterion A not met**: No manic episode; consider other diagnoses
- **Criterion B not met**: Does not meet threshold; may consider hypomania if other criteria partially met
- **Criterion C not met**: May qualify as hypomanic episode instead
- **Criterion D not met**: Substance/medication-induced or due to medical condition

## References
1. American Psychiatric Association. (2013). Diagnostic and Statistical Manual of Mental Disorders, Fifth Edition (DSM-5). Arlington, VA: American Psychiatric Publishing.
2. DSM-5-TR (2022) update for Bipolar and Related Disorders.

## How to Run
bash
python "DSM-5 Criteria for Bipolar Disorder/scripts/main.py" --patient_id <PATIENT_ID>
