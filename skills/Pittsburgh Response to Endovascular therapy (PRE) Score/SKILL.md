---
name: Pittsburgh Response to Endovascular therapy (PRE) Score
description: Identifies patients with anterior circulation large vessel occlusion (LVO) strokes likely to benefit from endovascular therapy.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
  - name: nihss
    type: integer
    description: Optional NIHSS score fallback if not found in database
  - name: aspects
    type: integer
    description: Optional ASPECTS score fallback if not found in database
outputs:
  - name: pre_score
    type: integer
    description: The PRE Score value
  - name: interpretation
    type: string
    description: Clinical interpretation of the PRE Score
---

# Pittsburgh Response to Endovascular therapy (PRE) Score

## Description
The PRE Score is a validated tool that predicts outcomes and may facilitate patient selection for endovascular therapy in anterior circulation large vessel occlusion (LVO) strokes. It incorporates the patient's age, initial NIHSS score, and pre-treatment CT ASPECTS to predict the likelihood of good functional outcome (mRS 0-2) after endovascular therapy.

## Clinical Use Case
Use in patients ≥18 years old, presenting within 8 hours of symptom onset, with anterior circulation (i.e., internal carotid, M1, or M2) LVO stroke. Apply with caution to patients with baseline morbidities.

## Calculation Steps
1. Obtain patient age (years)
2. Obtain NIH Stroke Scale (NIHSS) score
3. Obtain Alberta Stroke Program Early CT Score (ASPECTS) from most recent non-contrast CT
4. Calculate: PRE Score = (0.3 × Age) + (1.2 × NIHSS) + [3 × (10 - ASPECTS)]

## Interpretation
- **PRE Score -24 to +49**: Patient is likely to derive maximum benefit from endovascular reperfusion therapy if successful revascularization (TICI 2b/3) is achieved.
- **PRE Score ≥50**: Patient is least likely to benefit from endovascular therapy. Rate of good outcome (mRS 0-2) or final infarct size was not affected by TICI 2b/3 reperfusion in this group.

## How to Run
bash
python "Pittsburgh Response to Endovascular therapy (PRE) Score/scripts/main.py" --patient_id <PATIENT_ID> [--nihss <NIHSS>] [--aspects <ASPECTS>]

If NIHSS or ASPECTS values are not found in the database, provide them as command-line arguments.


## References
- Rangaraju S, et al. Pittsburgh Response to Endovascular therapy (PRE) score: a validated tool for predicting functional outcome after endovascular therapy in anterior circulation large vessel occlusion strokes. J Neurointerv Surg. 2015;7(11):783-789. doi:10.1136/neurintsurg-2014-011405
- Raza SA, et al. Pittsburgh response to endovascular therapy score as a predictor of functional outcome. Int J Stroke. 2017;12(4):411-418.