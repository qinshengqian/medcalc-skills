---
name: Rapid Arterial oCclusion Evaluation (RACE) Scale for Stroke
description: Pre-hospital and early in-hospital scale to predict large vessel occlusion (LVO) in acute ischemic stroke patients based on clinical examination findings.
inputs:
  - name: facial_palsy
    type: integer
    description: "Facial palsy score (0=absent, 1=mild-moderate, 2=severe/complete)"
  - name: arm_motor
    type: integer
    description: "Arm motor function score (0=normal, 1=mild-moderate, 2=severe/no antigravity)"
  - name: leg_motor
    type: integer
    description: "Leg motor function score (0=normal, 1=mild-moderate, 2=severe/no antigravity)"
  - name: head_gaze_deviation
    type: integer
    description: "Head and gaze deviation (0=absent, 1=present)"
  - name: agnosia
    type: integer
    description: "Agnosia score for non-dominant hemisphere stroke (0=absent, 1=present)"
  - name: aphasia
    type: integer
    description: "Aphasia score for dominant hemisphere stroke (0=absent, 1=mild-moderate, 2=severe)"
outputs:
  - name: race_score
    type: integer
    description: "Total RACE score (0-9)"
  - name: lvo_probability
    type: string
    description: "Probability of large vessel occlusion (Low: 0-4, High: 5-9)"
---

# Rapid Arterial oCclusion Evaluation (RACE) Scale for Stroke

## Description
The RACE Scale is a simplified clinical scale designed to predict the presence of large vessel occlusion (LVO) in patients with acute ischemic stroke. It was developed as a pre-hospital tool based on items from the NIHSS that are most predictive of LVO.

## Clinical Use Case
- Used in the emergency department or pre-hospital setting to rapidly stratify stroke patients likely to have a large vessel occlusion
- Helps guide early activation of interventional teams and expedite vascular imaging (CTA/MRA)
- Should be used in conjunction with, not as a replacement for, vascular imaging

## Calculation Steps
The RACE Scale evaluates 6 components:

### 1. Facial Palsy (0-2)
- 0: No facial palsy
- 1: Mild-moderate facial palsy (flattened nasolabial fold)
- 2: Severe/complete facial palsy

### 2. Arm Motor Function (0-2)
- 0: Normal motor function
- 1: Mild-moderate paresis (can raise arm with some effort but holds for <10 seconds)
- 2: Severe paresis (cannot raise arm or cannot sustain against gravity)

### 3. Leg Motor Function (0-2)
- 0: Normal motor function
- 1: Mild-moderate paresis (can raise leg with some effort but holds for <5 seconds)
- 2: Severe paresis (cannot raise leg or cannot sustain against gravity)

### 4. Head and Gaze Deviation (0-1)
- 0: No gaze deviation
- 1: Forced gaze deviation present (eyes and/or head deviated toward the lesion)

### 5. Agnosia (0-1) — assessed for RIGHT hemisphere (non-dominant) stroke
- 0: No agnosia/neglect
- 1: Agnosia/neglect present (hemi-inattention or extinction to bilateral simultaneous stimulation)

### 6. Aphasia (0-2) — assessed for LEFT hemisphere (dominant) stroke
- 0: No aphasia
- 1: Mild-moderate aphasia (can communicate but with difficulty)
- 2: Severe aphasia (cannot communicate or only fragments of speech)

### Scoring
**For LEFT hemisphere (dominant) stroke:** RACE = Facial palsy + Arm motor + Leg motor + Head/gaze deviation + Aphasia
**For RIGHT hemisphere (non-dominant) stroke:** RACE = Facial palsy + Arm motor + Leg motor + Head/gaze deviation + Agnosia

**Note:** Do NOT add both Aphasia and Agnosia — use one based on the affected hemisphere.

## Interpretation
- **Score 0-4**: Low probability of LVO — standard stroke pathway, IV thrombolysis if indicated
- **Score 5-9**: High probability of LVO — activate interventional team, expedite CTA/MRA for possible mechanical thrombectomy

A RACE score ≥5 has sensitivity of ~75-85% and specificity of ~60-70% for LVO.

## References
1. Perez de la Ossa N, et al. Stroke. 2014;45:87-91. "Rapid Arterial oCclusion Evaluation (RACE) Scale for LVO Detection"
2. Abstracted from NIH Stroke Scale (NIHSS) items

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>

The script will query the patient's admission record for physical examination findings, parse the neurological assessment, and calculate the RACE score automatically.