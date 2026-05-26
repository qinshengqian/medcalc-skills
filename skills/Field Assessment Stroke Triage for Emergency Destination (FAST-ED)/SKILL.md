---
name: Field Assessment Stroke Triage for Emergency Destination (FAST-ED)
description: Identifies large vessel occlusion stroke (LVOS) in the pre-hospital setting based on neurological examination findings.
inputs:
  - name: facial_palsy
    type: string
    description: "Facial palsy assessment: 'normal' (0), 'partial_or_complete' (1)"
  - name: arm_weakness
    type: string
    description: "Arm weakness assessment: 'no_drift' (0), 'drift' (1), 'no_movement' (2)"
  - name: speech_changes
    type: string
    description: "Speech changes assessment: 'absent' (0), 'mild_moderate' (1), 'severe_global_aphasia_mute' (2)"
  - name: eye_deviation
    type: string
    description: "Eye deviation assessment: 'absent' (0), 'partial' (1), 'forced' (2)"
  - name: denial_neglect
    type: string
    description: "Denial/neglect assessment: 'absent' (0), 'extinction_one_modality' (1), 'does_not_recognize_hand' (2)"
outputs:
  - name: fast_ed_score
    type: integer
    description: Total FAST-ED score (0-9)
  - name: lvos_probability
    type: string
    description: "Probability of large vessel occlusion: 'High' (score >=4) or 'Low to moderate' (score <4)"
---

# Field Assessment Stroke Triage for Emergency Destination (FAST-ED)

## Description
The FAST-ED scale is a prehospital stroke triage tool designed to rapidly identify patients with large vessel occlusion stroke (LVOS). It is derived from NIH Stroke Scale items that are most predictive of LVO, enabling EMS and emergency clinicians to triage patients directly to thrombectomy-capable stroke centers.

## Clinical Use Case
Use in the emergency or prehospital setting when a patient presents with acute stroke symptoms to determine the likelihood of a large vessel occlusion, which would warrant immediate CTA and neurointerventional team activation.

## Calculation Steps
The FAST-ED score is the sum of 5 components:

### 1. Facial Palsy (0-1 point)
- 0 = Normal or minor paralysis
- 1 = Partial or complete paralysis

### 2. Arm Weakness (0-2 points)
- 0 = No drift
- 1 = Drift or some effort against gravity
- 2 = No effort against gravity or no movement

### 3. Speech Changes (0-2 points)
- 0 = Absent
- 1 = Mild to moderate
- 2 = Severe, global aphasia or mute

### 4. Eye Deviation (0-2 points)
- 0 = Absent
- 1 = Partial
- 2 = Forced deviation

### 5. Denial/Neglect (0-2 points)
- 0 = Absent
- 1 = Extinction to bilateral simultaneous stimulation in only one sensory modality
- 2 = Does not recognize own hand or orients only to one side of the body

## Interpretation
- **Score ≥4**: High probability of large vessel occlusion (LVOS) — Prioritize direct transport to a thrombectomy-capable or comprehensive stroke center; activate neurointerventional team; push for immediate CTA.
- **Score <4**: Lower probability of LVOS — Transport to the nearest appropriate stroke center for further evaluation.

## Important Limitations
- Posterior circulation strokes (e.g., vertigo, ataxia, dysmetria) may score low; do not use this tool to "rule out" stroke when the history and examination are concerning.
- This tool assesses likelihood of LVO, not overall stroke severity.

## How to Run

python "Field Assessment Stroke Triage for Emergency Destination (FAST-ED)/scripts/main.py" --patient_id <PATIENT_ID>


The script automatically retrieves the patient's physical examination data from the EHR database, parses the neurological findings, calculates the FAST-ED score, and outputs the result with LVOS probability.

## References
- Lima FO, et al. Field Assessment Stroke Triage for Emergency Destination: A New Triage Tool to Rapidly Detect Symptomatic Large Vessel Occlusion Strokes. Stroke. 2016;47(8):1997-2002. doi:10.1161/STROKEAHA.116.013301
- MDCalc: https://www.mdcalc.com/calc/10633/field-assessment-stroke-triage-emergency-destination-fast-ed