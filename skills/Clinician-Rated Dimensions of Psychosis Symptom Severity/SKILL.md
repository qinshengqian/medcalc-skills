---
name: Clinician-Rated Dimensions of Psychosis Symptom Severity (CRDPSS)
description: An 8-item clinician-rated scale assessing the severity of psychosis symptom dimensions including hallucinations, delusions, disorganized speech, abnormal psychomotor behavior, negative symptoms, impaired cognition, depression, and mania over the past 7 days.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to retrieve clinical data from the EHR
outputs:
  - name: Hallucinations
    type: integer
    description: Severity of hallucinations (0-4 scale; 0=absent, 1=mild, 2=moderate, 3=severe, 4=extreme)
  - name: Delusions
    type: integer
    description: Severity of delusions (0-4 scale; 0=absent, 1=mild, 2=moderate, 3=severe, 4=extreme)
  - name: Disorganized_speech
    type: integer
    description: Severity of disorganized speech (0-4 scale; 0=absent, 1=mild, 2=moderate, 3=severe, 4=extreme)
  - name: Abnormal_psychomotor_behavior
    type: integer
    description: Severity of abnormal psychomotor behavior (0-4 scale; 0=absent, 1=mild, 2=moderate, 3=severe, 4=extreme)
  - name: Negative_symptoms
    type: integer
    description: Severity of negative symptoms - restricted emotional expression or avolition (0-4 scale; 0=absent, 1=mild, 2=moderate, 3=severe, 4=extreme)
  - name: Impaired_cognition
    type: integer
    description: Severity of impaired cognition (0-4 scale; 0=absent, 1=mild, 2=moderate, 3=severe, 4=extreme)
  - name: Depression
    type: integer
    description: Severity of depression (0-4 scale; 0=absent, 1=mild, 2=moderate, 3=severe, 4=extreme)
  - name: Mania
    type: integer
    description: Severity of mania (0-4 scale; 0=absent, 1=mild, 2=moderate, 3=severe, 4=extreme)
  - name: Total
    type: integer
    description: Sum of all 8 domain scores (range 0-32)
---

# Clinician-Rated Dimensions of Psychosis Symptom Severity (CRDPSS)

## Description
The CRDPSS is an 8-item clinician-rated measure developed for DSM-5 to assess the dimensional severity of psychosis symptoms in daily clinical practice. It captures meaningful variations in symptom severity across eight domains over the past 7 days, aiding in treatment planning, prognostic decision-making, and research.

## Clinical Use Case
The CRDPSS is used when a clinician needs to:
- Dimensionally assess the severity of psychotic symptoms alongside mood symptoms
- Determine the relative contributions of psychotic vs. mood features in a presentation
- Track changes in symptom severity over time (at 7-day intervals)
- Differentiate whether a presentation is psychosis-dominant or mood-dominant

## Calculation Steps
1. Retrieve the patient's clinical data from the EHR, including psychiatric assessment notes, admission records, and examination reports.
2. For each of the 8 domains, assign a severity rating based on the clinical documentation:
   - **0** = Absent: No evidence of symptom
   - **1** = Mild: Symptom present but minimal; little impact on functioning
   - **2** = Moderate: Symptom clearly present with some functional impact
   - **3** = Severe: Symptom markedly present with significant functional impairment
   - **4** = Extreme: Symptom at maximum severity with profound impairment
3. Domain scoring guidelines:
   - **Hallucinations**: Rate based on frequency, duration, and impact. Intermittent, mood-congruent hallucinations = mild (1); frequent or distressing = moderate (2); persistent with significant impact = severe (3); overwhelming/commanding = extreme (4)
   - **Delusions**: Rate based on conviction, fixity, and impact. Grandiose delusions with some retained reality testing = moderate (2); firmly held with significant behavior change = severe (3); completely systematized with total behavioral dominance = extreme (4)
   - **Disorganized speech**: Rate based on degree of thought process disruption. Tangentiality/flight of ideas without frank disorganization = mild (1); moderate derailment = moderate (2); severely disorganized = severe (3); incoherent = extreme (4)
   - **Abnormal psychomotor behavior**: Rate based on degree of motor abnormality. Increased activity with redirectability = moderate-severe (2-3); catatonic features = severe-extreme (3-4)
   - **Negative symptoms**: Rate restricted emotional expression, avolition, alogia, anhedonia, asociality. Absent if not prominent = 0
   - **Impaired cognition**: Rate attention, memory, orientation, executive function. Distractibility with variable orientation = mild (1)
   - **Depression**: Rate depressed mood, anhedonia, guilt, suicidal ideation. Absent if no depressive features = 0
   - **Mania**: Rate elevated/irritable mood, energy, activity, grandiosity, decreased need for sleep. Clear manic syndrome with multiple features = severe (3)
4. Sum all 8 domain scores for the total CRDPSS score (range 0-32).

## Interpretation
- **Total Score**: Higher scores indicate greater overall psychosis/mood symptom burden
- **Domain-specific high scores** (≥3) indicate significant and problematic areas warranting further assessment and treatment
- **Dominant syndrome determination**: The calculator compares core psychotic domain scores (Hallucinations, Delusions, Disorganized speech) against mood domain scores (Mania, Depression). If psychotic features are documented as mood-congruent AND occurring exclusively during mood episodes, the presentation is classified as mood-dominant even if raw psychosis scores are numerically higher, since mood-congruent psychosis in the context of a mood episode is secondary to the mood disturbance.
- For bipolar disorder with psychotic features: mood-congruent psychotic features typically score lower on psychosis dimensions than the mood domain, confirming a mood-dominant presentation

## References
- American Psychiatric Association. DSM-5 Clinician-Rated Dimensions of Psychosis Symptom Severity. APA, 2018.
- Jeong JH, Kim SW, Lee BJ, et al. The factor structure and clinical utility of clinician-rated dimensions of psychosis symptom severity in patients with recent-onset psychosis. Psychiatry Res. 2022;310:114420.
- Berendsen S, van der Veen NM, van Tricht MJ, de Haan L. Psychometric properties of the DSM-5 clinician-rated dimensions of psychosis symptom severity. Schizophr Res. 2020;216:416-421.

## How to Run
bash
python "Clinician-Rated Dimensions of Psychosis Symptom Severity/scripts/main.py" --patient_id <PATIENT_ID>

Replace `<PATIENT_ID>` with the actual patient identifier (e.g., P000844_4b216000).