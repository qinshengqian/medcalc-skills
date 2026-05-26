---
name: Brief Psychiatric Rating Scale (BPRS)
description: An 18-item clinician-rated scale measuring the severity of psychiatric symptoms across multiple domains including somatic concern, anxiety, emotional withdrawal, conceptual disorganization, guilt, tension, mannerisms, grandiosity, depressive mood, hostility, suspiciousness, hallucinatory behavior, motor retardation, uncooperativeness, unusual thought content, blunted affect, excitement, and disorientation.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to query clinical data from the EHR
outputs:
  - name: total_score
    type: integer
    description: Sum of all 18 item scores (range 18-126)
  - name: item_scores
    type: object
    description: Individual scores for each of the 18 BPRS items
  - name: factor_scores
    type: object
    description: Scores for the 5 BPRS factor clusters (Anxiety/Depression, Anergia, Thought Disorder, Activation, Hostile/Suspiciousness)
  - name: severity
    type: string
    description: Overall symptom severity classification based on total score
---

# Brief Psychiatric Rating Scale (BPRS)

## Description
The Brief Psychiatric Rating Scale (BPRS) is an 18-item clinician-rated instrument that evaluates the severity of a broad range of psychiatric symptoms. Each item is rated on a 7-point Likert scale from 1 (not present) to 7 (extremely severe). It is one of the most widely used scales for assessing treatment response in clinical trials and is applicable across diagnostic categories.

## Clinical Use Case
The BPRS is used to:
- Establish a baseline severity of global psychiatric symptom burden
- Track treatment response across multiple symptom domains
- Identify predominant symptom clusters (e.g., psychotic, activation, withdrawal)
- Guide treatment planning by highlighting the most severe symptom domains

## Calculation Steps

### Step 1: Retrieve Patient Data
Query the EHR for:
- Admission records (chief complaints, present illness, physical examination)
- Psychiatric examination reports (mental status examination findings)
- Diagnostic records
- Vital signs (for somatic/autonomic items)
- Laboratory results (to rule out medical/otoxicological etiologies)

### Step 2: Score Each of the 18 Items
Each item is rated 1 (not present) to 7 (extremely severe):

1. **Somatic Concern**: Degree of concern over physical health
2. **Anxiety**: Worry, fear, or distress with autonomic signs
3. **Emotional Withdrawal**: Lack of spontaneous interaction or engagement
4. **Conceptual Disorganization**: Disordered thought process, tangentiality, loose associations
5. **Guilt Feelings**: Self-blame, remorse, or shame
6. **Tension**: Physical and motor signs of nervousness
7. **Mannerisms and Posturing**: Unusual or bizarre motor behavior
8. **Grandiosity**: Exaggerated self-importance or inflated self-esteem
9. **Depressive Mood**: Sadness, hopelessness, or despondency
10. **Hostility**: Animosity, irritability, or verbal aggression
11. **Suspiciousness**: Distrust, paranoid ideation, or persecution beliefs
12. **Hallucinatory Behavior**: Perceptions without external stimuli
13. **Motor Retardation**: Slowed movements, reduced psychomotor activity
14. **Uncooperativeness**: Resistance, defiance, or refusal to engage
15. **Unusual Thought Content**: Delusions, bizarre ideas, or thought content abnormalities
16. **Blunted Affect**: Reduced emotional expression or reactivity
17. **Excitement**: Heightened arousal, pressured speech, hyperactivity
18. **Disorientation**: Confusion about person, place, or time

### Step 3: Calculate Total Score
Sum all 18 item scores (range: 18-126)

### Step 4: Calculate Factor Scores
Using the Overall & Gorham factor structure:
- **Anxiety/Depression**: Items 1, 2, 5, 9
- **Anergia**: Items 3, 13, 16, 18
- **Thought Disorder**: Items 4, 8, 12, 15
- **Activation**: Items 6, 7, 17
- **Hostile/Suspiciousness**: Items 10, 11, 14

### Step 5: Interpret Severity
- Total score 18-39: Low symptom severity
- Total score 40-50: Moderate symptom severity
- Total score 51-75: Marked symptom severity
- Total score >75: Severe/very severe symptom severity

## Interpretation
- Higher total scores indicate greater overall psychiatric symptom burden
- Factor scores help identify predominant symptom clusters
- The Thought Disorder factor is particularly relevant for psychotic presentations
- The Activation factor captures manic/hyperactive features
- Serial BPRS administrations (typically weekly) track treatment response
- A ≥20% reduction in total score is considered minimal improvement; ≥40% is considered significant improvement

## References
1. Overall JE, Gorham DR. The Brief Psychiatric Rating Scale. Psychological Reports. 1962;10(3):799-812.
2. Ventura J, et al. Manual for the Expanded Brief Psychiatric Rating Scale. International Journal of Methods in Psychiatric Research. 1993;3:227-244.
3. Leucht S, et al. The BPRS as a tool for outcome measurement in clinical trials. Psychopharmacology. 2005;180:9-16.

## How to Run
bash
python "Brief Psychiatric Rating Scale (BPRS)/scripts/main.py" --patient_id <PATIENT_ID>
