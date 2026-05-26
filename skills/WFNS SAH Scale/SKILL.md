---
name: WFNS SAH Scale
description: World Federation of Neurosurgical Societies Subarachnoid Hemorrhage Scale for clinical grading of SAH severity
inputs:
  - name: gcs_total
    type: integer
    description: Total Glasgow Coma Scale score (3-15)
  - name: focal_deficit
    type: boolean
    description: Presence of focal neurological deficit (e.g., hemiparesis, aphasia, cranial nerve palsy)
outputs:
  - name: wfns_grade
    type: integer
    description: WFNS SAH Grade (I-V)
  - name: severity
    type: string
    description: Severity classification based on WFNS grade
---

# WFNS SAH Scale

## Description
The World Federation of Neurosurgical Societies (WFNS) Subarachnoid Hemorrhage (SAH) Scale is a clinical grading system used to classify the severity of aneurysmal subarachnoid hemorrhage. It is based on the Glasgow Coma Scale (GCS) score and the presence or absence of focal neurological deficits.

## Clinical Use Case
The WFNS Scale is used to:
- Classify the clinical severity of SAH at presentation
- Guide decisions regarding aneurysm treatment (clipping vs. coiling)
- Determine the intensity of ICU monitoring required
- Provide prognostic information regarding outcomes
- Standardize communication between providers about SAH severity

## Calculation Steps
The WFNS Grade is determined using the following criteria:

| WFNS Grade | GCS Score | Focal Deficit |
|------------|-----------|---------------|
| I | 15 | Absent |
| II | 13–14 | Absent |
| III | 13–14 | Present |
| IV | 7–12 | Present or Absent |
| V | 3–6 | Present or Absent |

**Key Rules:**
1. For GCS 15: Grade I only if no deficit; with deficit, classify as Grade III
2. For GCS 13–14: Distinguished by presence (Grade III) or absence (Grade II) of deficit
3. For GCS 7–12: Always Grade IV regardless of deficit status
4. For GCS 3–6: Always Grade V regardless of deficit status

**Focal neurological deficits** include: hemiparesis, aphasia, hemianopsia, cranial nerve palsies, and other lateralizing signs. Headache, nausea, and neck stiffness are NOT focal deficits.

## Interpretation

| WFNS Grade | Severity | Mortality Risk | Clinical Implication |
|------------|----------|----------------|---------------------|
| I | Mild | ~5% | Good condition; early aneurysm treatment recommended |
| II | Mild-Moderate | ~10% | Alert with mild impairment; early aneurysm treatment recommended |
| III | Moderate | ~20% | Alert with focal deficit; early aneurysm treatment, close monitoring |
| IV | Severe | ~40% | Significant impairment; aggressive ICU care, consider aneurysm treatment |
| V | Very Severe | ~60%+ | Deep coma; maximum supportive care, family counseling |

## References
- Report of World Federation of Neurological Surgeons Committee on a Universal Subarachnoid Hemorrhage Grading Scale. J Neurosurg. 1988;68(6):985-986.
- Rosen DS, Macdonald RL. Subarachnoid hemorrhage grading scales: a systematic review. Neurocrit Care. 2005;2(2):110-118.

## How to Run
bash
python WFNS\ SAH\ Scale/scripts/main.py --patient_id <PATIENT_ID> [--gcs <GCS_SCORE>]

If GCS is not found in the database, provide it explicitly via the optional --gcs argument (3-15).
