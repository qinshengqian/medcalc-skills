---
name: NIH Stroke Scale/Score (NIHSS)
description: Quantifies stroke severity based on 11 neurological examination items including level of consciousness, gaze, visual fields, facial palsy, motor function, ataxia, sensation, language, dysarthria, and extinction/inattention.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: total_nihss_score
    type: integer
    description: Total NIHSS score ranging from 0 (no deficit) to 42 (maximum deficit)
  - name: severity_classification
    type: string
    description: Stroke severity classification based on total score
---

# NIH Stroke Scale/Score (NIHSS)

## Description
The NIH Stroke Scale (NIHSS) is a 15-item neurological examination scale used to quantify the severity of stroke. It assesses level of consciousness, gaze, visual fields, facial palsy, motor arms, motor legs, limb ataxia, sensory, best language, dysarthria, and extinction/inattention. The total score ranges from 0 (no neurological deficit) to 42 (maximum deficit).

## Clinical Use Case
- Baseline assessment of stroke severity at presentation
- Tracking neurological changes over time
- Guiding treatment decisions (e.g., thrombolysis eligibility)
- Predicting outcomes and prognosis

## Calculation Steps
The NIHSS consists of 11 items (15 sub-items) each scored as follows:

1. **1a. Level of Consciousness** (0-3): 0=Alert, 1=Not alert/arousable by minor stimulation, 2=Not alert/requires repeated stimulation, 3=Unresponsive
2. **1b. LOC Questions** (0-2): 0=Answers both correctly, 1=Answers one correctly, 2=Answers neither correctly
3. **1c. LOC Commands** (0-2): 0=Performs both correctly, 1=Performs one correctly, 2=Performs neither correctly
4. **2. Best Gaze** (0-2): 0=Normal, 1=Partial gaze palsy, 2=Forced deviation
5. **3. Visual Fields** (0-3): 0=No visual loss, 1=Partial hemianopia, 2=Complete hemianopia, 3=Bilateral hemianopia
6. **4. Facial Palsy** (0-3): 0=Normal, 1=Minor paralysis, 2=Partial paralysis, 3=Complete paralysis
7. **5a. Motor Arm - Left** (0-4): 0=No drift, 1=Drift, 2=Some effort against gravity, 3=No effort against gravity, 4=No movement
8. **5b. Motor Arm - Right** (0-4): Same scale
9. **6a. Motor Leg - Left** (0-4): Same scale
10. **6b. Motor Leg - Right** (0-4): Same scale
11. **7. Limb Ataxia** (0-2): 0=Absent, 1=Present in one limb, 2=Present in two limbs
12. **8. Sensory** (0-2): 0=Normal, 1=Mild-moderate loss, 2=Severe-total loss
13. **9. Best Language** (0-3): 0=No aphasia, 1=Mild-moderate aphasia, 2=Severe aphasia, 3=Mute
14. **10. Dysarthria** (0-2): 0=Normal, 1=Mild-moderate slurring, 2=Severe/unintelligible or mute
15. **11. Extinction/Inattention** (0-2): 0=No abnormality, 1=Inattention to one modality, 2=Profound inattention to more than one modality

## Interpretation
- **0**: No stroke symptoms
- **1-4**: Minor stroke
- **5-15**: Moderate stroke
- **16-20**: Moderate-to-severe stroke
- **21-42**: Severe stroke

## References
- Brott T, Adams HP Jr, Olinger CP, et al. Measurements of acute cerebral infarction: a clinical examination scale. Stroke. 1989;20(7):864-870.
- Lyden P, Brott T, Tilley B, et al. Improved reliability of the NIH Stroke Scale using video training. NINDS TPA Stroke Study Group. Stroke. 1994;25(11):2220-2226.

## How to Run
bash
python "NIH Stroke Scale-Score NIHSS/scripts/main.py" --patient_id <PATIENT_ID>
