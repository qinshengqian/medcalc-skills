---
name: DSM-5 Criteria for Major Depressive Disorder
description: Diagnostic criteria for major depressive disorder (MDD). Systematically evaluates whether a patient meets all five DSM-5 criteria for MDD based on EHR clinical data.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: criterion_A_symptoms
    type: object
    description: Assessment of each of the 9 DSM-5 depressive symptoms (A1-A9), indicating presence/absence and whether at least one core symptom is endorsed
  - name: criterion_A_met
    type: boolean
    description: Whether Criterion A is met (≥5 symptoms including depressed mood or anhedonia)
  - name: criterion_B_met
    type: boolean
    description: Whether Criterion B is met (clinically significant distress or impairment)
  - name: criterion_C_met
    type: boolean
    description: Whether Criterion C is met (not attributable to substance effects)
  - name: criterion_D_met
    type: boolean
    description: Whether Criterion D is met (not better explained by psychotic disorders)
  - name: criterion_E_met
    type: boolean
    description: Whether Criterion E is met (no history of manic/hypomanic episode)
  - name: all_criteria_met
    type: boolean
    description: Whether all DSM-5 criteria for MDD are satisfied
  - name: diagnosis
    type: string
    description: Final diagnostic conclusion (MDD criteria met or not met)
---

# DSM-5 Criteria for Major Depressive Disorder

## Description
Systematically evaluates whether a patient meets all five DSM-5 diagnostic criteria for Major Depressive Disorder (MDD) based on clinical data extracted from the EHR.

## Clinical Use Case
Used when a clinician needs to formally verify that a patient's symptom profile satisfies the DSM-5 criteria for MDD, particularly after screening tools (PHQ-4, PHQ-9, GAD-7) have indicated clinically significant depressive symptoms and other assessments (e.g., SAD PERSONS for suicide risk) have been completed.

## Calculation Steps

### Criterion A: Symptom Count
At least 5 of the following 9 symptoms must be present during the same 2-week period, representing a change from previous functioning. At least one must be (A1) depressed mood or (A2) loss of interest/pleasure:

| Code | Symptom |
|------|---------|
| A1 | Depressed mood most of the day, nearly every day |
| A2 | Markedly diminished interest or pleasure in all or almost all activities most of the day, nearly every day |
| A3 | Significant weight change or appetite change nearly every day |
| A4 | Insomnia or hypersomnia nearly every day |
| A5 | Psychomotor agitation or retardation nearly every day |
| A6 | Fatigue or loss of energy nearly every day |
| A7 | Feelings of worthlessness or excessive/inappropriate guilt nearly every day |
| A8 | Diminished ability to think/concentrate, or indecisiveness, nearly every day |
| A9 | Recurrent thoughts of death, suicidal ideation, or suicide attempt |

### Criterion B: Clinically Significant Impairment
Symptoms cause clinically significant distress or impairment in social, occupational, or other important areas of functioning.

### Criterion C: Not Substance/Medical-Induced
The episode is not attributable to the physiological effects of a substance or another medical condition.

### Criterion D: Not Better Explained by Psychotic Disorder
The occurrence is not better explained by schizoaffective disorder, schizophrenia, or other psychotic spectrum disorders.

### Criterion E: No Manic/Hypomanic Episodes
There has never been a manic episode or hypomanic episode (unless substance-induced or attributable to another medical condition).

### Final Determination
All five criteria (A through E) must be met for a diagnosis of MDD.

## Interpretation
- **All criteria met**: Patient meets DSM-5 diagnostic criteria for MDD; proceed with treatment planning
- **Criterion A not met**: Fewer than 5 symptoms, or no core symptom (A1/A2); consider other diagnoses
- **Criterion B not met**: Symptoms do not cause significant impairment; may subthreshold or adjustment disorder
- **Criterion C not met**: Symptoms may be substance/medical-induced; address underlying cause first
- **Criterion D not met**: Consider psychotic spectrum differential diagnosis
- **Criterion E not met**: Consider bipolar disorder; requires different treatment approach

## References
1. American Psychiatric Association. Diagnostic and Statistical Manual of Mental Disorders, 5th Edition (DSM-5). Arlington, VA: American Psychiatric Association, 2013.
2. First MB, et al. Structured Clinical Interview for DSM-5 (SCID-5). Arlington, VA: American Psychiatric Association, 2015.

## How to Run
bash
python "DSM-5 Criteria for Major Depressive Disorder/scripts/main.py" --patient_id <PATIENT_ID>
