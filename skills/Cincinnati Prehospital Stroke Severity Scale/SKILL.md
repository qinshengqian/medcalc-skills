---
name: Cincinnati Prehospital Stroke Severity Scale (CP-SSS)
description: Predicts large vessel occlusion (LVO) and severe stroke in patients with stroke symptoms using 4 clinical components.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: cpsss_score
    type: integer
    description: Total CP-SSS score (0-4), higher values indicate greater likelihood of LVO
  - name: gaze_deviation
    type: integer
    description: Score for conjugate gaze deviation (0 or 1)
  - name: consciousness
    type: integer
    description: Score for level of consciousness based on age/month questions (0 or 1)
  - name: command_following
    type: integer
    description: Score for ability to follow commands - close eyes/open-close hand (0 or 1)
  - name: arm_drift
    type: integer
    description: Score for inability to hold arm up for 10 seconds (0 or 1)
  - name: interpretation
    type: string
    description: Clinical interpretation of the score regarding LVO likelihood
---

# Cincinnati Prehospital Stroke Severity Scale (CP-SSS)

## Description
The Cincinnati Prehospital Stroke Severity Scale (CP-SSS) is a validated clinical tool that predicts large vessel occlusion (LVO) and severe stroke in patients presenting with acute stroke symptoms. It was derived and validated by Katz et al. (2015) to help identify patients who may benefit from emergent endovascular therapy.

## Clinical Use Case
- Use in patients with signs and symptoms of acute ischemic stroke
- Helps differentiate severe stroke/LVO from smaller distal events
- Guides triage decisions regarding activation of neurointerventional team and prioritization of vascular imaging
- Score ≥2 suggests high likelihood of LVO and should prompt urgent vascular imaging (CTA)

## Calculation Steps
The CP-SSS consists of 4 components, each scored 0 or 1:

1. **Conjugate Gaze Deviation** (0 or 1)
   - 0 = No forced gaze deviation
   - 1 = Conjugate gaze deviation present (forced gaze that cannot be overcome)

2. **Level of Consciousness** (0 or 1)
   - Ask patient their age and the current month
   - 0 = Both correct
   - 1 = One or neither correct

3. **Command Following** (0 or 1)
   - Ask patient to close eyes and open/close hand
   - 0 = Follows both commands
   - 1 = Follows one or neither command

4. **Arm Drift** (0 or 1)
   - Instruct patient to hold arm (either or both) up for 10 seconds
   - 0 = Can hold arm up for 10 seconds
   - 1 = Cannot hold arm up for 10 seconds (drift or no movement)

**Total Score = Sum of all components (range 0-4)**

## Interpretation
- **Score 0-1**: Low likelihood of LVO; standard stroke pathway
- **Score ≥2**: High likelihood of LVO; consider:
  - STAT neurological consultation
  - STAT CT head without contrast
  - STAT CTA head and neck with contrast
  - Activation of neurointerventional team for potential mechanical thrombectomy
- **Score 3-4**: Very high likelihood of LVO; urgent endovascular evaluation warranted

## Data Extraction Logic
The script extracts clinical findings from the EHR database:
- **Gaze deviation**: Inferred from examination_report findings (direct gaze keywords), imaging findings (hyperdense vessel sign, LVO indicators), and diagnostic records. Also inferred from MCA stroke syndrome patterns (MCA stroke + hemiparesis/aphasia strongly suggests gaze preference).
- **Consciousness**: Inferred from documented aphasia, confusion, or inability to answer questions
- **Command following**: Inferred from documented aphasia, hemiparesis, or neurological deficits
- **Arm drift**: Inferred from documented hemiparesis, motor weakness, or examination findings

When explicit bedside exam documentation is unavailable, the script uses clinical inference from:
- Diagnostic records (aphasia, hemiparesis, dysarthria)
- Examination report findings (motor deficits, cortical signs, imaging indicators of LVO)
- Stroke syndrome patterns (MCA territory stroke with hemiparesis and aphasia)
- NIHSS-like severity indicators

## References
- Katz BS, et al. Design and Validation of a Prehospital Scale to Predict Large Vessel Occlusion Stroke. Stroke. 2015;46:1508-1512.
- Kummer BR, et al. External Validation of the Cincinnati Prehospital Stroke Severity Scale. J Stroke Cerebrovasc Dis. 2016;25(5):1150-1155.

## How to Run
bash
python "Cincinnati Prehospital Stroke Severity Scale/scripts/main.py" --patient_id <PATIENT_ID>
