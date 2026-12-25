---
name: Barnes Akathisia Rating Scale (BARS)
description: A four-item clinician-rated scale for assessing the presence and severity of drug-induced akathisia, including objective observations, subjective awareness, subjective distress, and a global clinical assessment.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to retrieve clinical data from the EHR database.
outputs:
  - name: objective_akathisia
    type: integer
    description: Score (0-3) for observed restless movements during clinical examination.
  - name: subjective_awareness
    type: integer
    description: Score (0-3) for patient's reported awareness of inner restlessness.
  - name: subjective_distress
    type: integer
    description: Score (0-3) for patient's reported distress related to restlessness.
  - name: global_assessment
    type: integer
    description: Score (0-3) for overall clinical judgment of akathisia severity.
  - name: bars_total
    type: integer
    description: Total BARS score (0-12), sum of all four items.
---

# Barnes Akathisia Rating Scale (BARS)

## Description
The Barnes Akathisia Rating Scale (BARS) is a widely used, validated, four-item clinician-rated instrument for assessing the presence and severity of drug-induced akathisia. It evaluates both objective (observed motor restlessness) and subjective (patient-reported inner restlessness and distress) components, culminating in a global clinical assessment. The scale is the gold standard in both clinical practice and research for quantifying akathisia.

## Clinical Use Case
BARS is used when a patient on antipsychotic or other dopamine-blocking medications presents with symptoms suggestive of akathisia, such as:
- Complaints of inner restlessness or a compelling urge to move
- Observed fidgeting, pacing, shuffling of legs/feet, or inability to remain seated
- Distress related to the restlessness

It helps clinicians formally characterize and grade akathisia severity to guide treatment decisions (e.g., dose reduction, medication switch, or addition of symptomatic treatments like beta-blockers or anticholinergics).

## Calculation Steps

### Item 1: Objective Akathisia (0-3)
Observe the patient seated and standing for at least 2 minutes each during neutral conversation:
- **0**: No restless movements; normal occasional fidgety movements
- **1**: Presence of characteristic restless movements (shuffling/tramping legs, swinging legs, foot tapping, hand wringing) — mild
- **2**: Moderate restlessness with characteristic movements; patient may have difficulty remaining seated
- **3**: Severe restlessness; patient unable to stay seated, constant pacing or marching on the spot

### Item 2: Subjective Awareness of Restlessness (0-3)
Elicit by direct questioning:
- **0**: No awareness of restlessness
- **1**: Non-specific inner restlessness
- **2**: Awareness of difficulty keeping legs still or inner urge to move legs specifically
- **3**: Compelling urge to move legs or whole body; must move to relieve discomfort

### Item 3: Subjective Distress Related to Restlessness (0-3)
Assess the degree of distress caused by the restlessness:
- **0**: No distress
- **1**: Mild distress
- **2**: Moderate distress
- **3**: Severe distress

### Item 4: Global Clinical Assessment of Akathisia (0-3)
Integrate all observations and patient report:
- **0**: Absent — no evidence of akathisia
- **1**: Questionable — very mild restlessness, not clearly akathisia
- **2**: Mild to moderate akathisia
- **3**: Severe akathisia

### Total Score
Sum of Items 1-4, ranging from 0 to 12.

## Interpretation
| Total Score | Severity |
|-------------|----------|
| 0 | No akathisia |
| 1-2 | Questionable/borderline akathisia |
| 3-5 | Mild akathisia |
| 6-8 | Moderate akathisia |
| 9-12 | Severe akathisia |

The Global Assessment alone also provides a clinical severity rating:
- 0 = Absent
- 1 = Questionable
- 2 = Mild-moderate
- 3 = Severe

## How to Run
bash
python "Barnes Akathisia Rating Scale (BARS)/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Barnes, T. R. E. (2003). The Barnes Akathisia Rating Scale - Revisited. Journal of Psychopharmacology, 17(4), 365-370.
2. Barnes, T. R. (1989). A rating scale for drug-induced akathisia. British Journal of Psychiatry, 154, 672-676.
3. Sachdev, P. (1994). A rating scale for acute drug-induced akathisia: Development, reliability, and validity. Biological Psychiatry, 35(4), 263-271.