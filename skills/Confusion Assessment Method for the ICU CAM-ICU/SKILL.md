---
name: Confusion Assessment Method for the ICU (CAM-ICU)
description: Assesses for the presence of delirium in ICU and non-ICU patients using 4 features: acute onset/fluctuating course, inattention, altered level of consciousness, and disorganized thinking.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
outputs:
  - name: cam_icu_result
    type: string
    description: Whether delirium is present (Positive) or absent (Negative) based on CAM-ICU criteria
  - name: feature_1_acute_onset_fluctuating
    type: string
    description: Feature 1 - Acute onset or fluctuating course (Positive/Negative)
  - name: feature_2_inattention
    type: string
    description: Feature 2 - Inattention (Positive/Negative)
  - name: feature_3_altered_loc
    type: string
    description: Feature 3 - Altered level of consciousness (Positive/Negative)
  - name: feature_4_disorganized_thinking
    type: string
    description: Feature 4 - Disorganized thinking (Positive/Negative)
---

# Confusion Assessment Method for the ICU (CAM-ICU)

## Description
The CAM-ICU is a validated, rapid bedside tool for detecting delirium in both ICU and non-ICU settings. It assesses four key features of delirium and determines their presence based on clinical data from the EHR, including admission records, physical examinations, and nursing assessments.

## Clinical Use Case
Used to screen for delirium in hospitalized patients, particularly those who are elderly, post-surgical, or critically ill. Essential for determining the need for enhanced monitoring, delirium prevention interventions, and escalation of care.

## Calculation Steps
The CAM-ICU evaluates 4 features:

1. **Feature 1: Acute Onset or Fluctuating Course** — Is there an acute change in mental status from baseline? OR has the mental status fluctuated in the past 24 hours? Determined from clinical notes describing acute change, fluctuating symptoms, or altered mental status.

2. **Feature 2: Inattention** — Does the patient have difficulty focusing attention? Determined from documented inattention, errors on attention testing (e.g., ASE letters, months backward, spelling), or inability to maintain focus.

3. **Feature 3: Altered Level of Consciousness** — Is the patient's level of consciousness anything other than alert and calm (RASS 0)? This includes drowsy (RASS -1), restless (RASS +1 to +2), or any other altered state.

4. **Feature 4: Disorganized Thinking** — Does the patient demonstrate disorganized thinking? Determined from documented disorientation, illogical responses, errors on yes/no questions, or inability to follow commands.

**Delirium Decision Rule:**
- Delirium is PRESENT if: Feature 1 (+) AND Feature 2 (+) AND (Feature 3 (+) OR Feature 4 (+))
- Delirium is ABSENT if the above criteria are not met

## Interpretation
- **CAM-ICU Positive**: Delirium is present. Requires enhanced monitoring, identification and treatment of underlying causes, non-pharmacological delirium management, and consideration of care escalation.
- **CAM-ICU Negative**: No delirium detected. Continue routine monitoring; reassess if clinical status changes.

## References
- Ely EW, et al. Evaluation of delirium in critically ill patients: validation of the Confusion Assessment Method for the Intensive Care Unit (CAM-ICU). Crit Care Med. 2001;29(7):1370-1379.
- Gusmao-Flores D, et al. The Confusion Assessment Method for the Intensive Care Unit (CAM-ICU) and Intensive Care Delirium Screening Checklist (ICDSC) for the diagnosis of delirium: a systematic review and meta-analysis. Crit Care. 2012;16(4):R115.

## How to Run

python "Confusion Assessment Method for the ICU CAM-ICU/scripts/main.py" --patient_id <PATIENT_ID>
