---
name: Confusion Assessment Method for the ICU (CAM-ICU)
description: Screens for delirium in ICU and non-ICU hospitalized patients using 4 features: acute onset/fluctuating course, inattention, altered level of consciousness, and disorganized thinking.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: cam_icu_result
    type: string
    description: "Positive", "Negative", or "Unable to Assess" for delirium
  - name: feature_1_acute_onset_fluctuating
    type: string
    description: Whether Feature 1 (Acute Onset or Fluctuating Course) is positive
  - name: feature_2_inattention
    type: string
    description: Whether Feature 2 (Inattention) is positive or "Unable to Assess" if patient unarousable
  - name: feature_3_altered_loc
    type: string
    description: Whether Feature 3 (Altered Level of Consciousness) is positive
  - name: feature_4_disorganized_thinking
    type: string
    description: Whether Feature 4 (Disorganized Thinking) is positive or "Unable to Assess" if patient unarousable
  - name: rass_estimate
    type: integer
    description: Estimated Richmond Agitation-Sedation Scale score (-5 to +4)
  - name: deeply_sedated_unarousable
    type: boolean
    description: Whether patient is deeply sedated/unarousable (RASS -4 or -5), precluding CAM-ICU assessment
---

# Confusion Assessment Method for the ICU (CAM-ICU)

## Description
The CAM-ICU is a validated delirium screening tool originally developed for ICU patients but widely used across hospital settings. It assesses four key features of delirium and determines their presence through a structured algorithm.

## Clinical Use Case
Used to screen for delirium in hospitalized patients, particularly those who are non-verbal or mechanically ventilated. Essential for identifying delirium early to guide monitoring level and interventions. Helpful in conjunction with acuity scores (e.g., NEWS) to determine whether escalation to a higher level of care is needed.

## Calculation Steps
The CAM-ICU assesses 4 features:

### Feature 1: Acute Onset or Fluctuating Course
- Is there an acute change in mental status from baseline?
- OR has the patient's mental status fluctuated in the past 24 hours?
- Source: Admission records, nursing notes, clinical observations
- Positive if either acute change OR fluctuating course is documented

### Feature 2: Inattention
- Assessed using ASE (Attention Screening Examination) letters test or picture test
- Letters test: Patient asked to squeeze hand when letter 'A' is spoken in sequence (e.g., SAVEAHAART)
- Errors ≥ 3 out of 10 = inattention positive
- Clinical indicators: difficulty maintaining focus, errors on serial questions, cannot complete months backward
- Positive if inattention is clinically evident or documented

### Feature 3: Altered Level of Consciousness
- Assessed using RASS (Richmond Agitation-Sedation Scale)
- RASS ≠ 0 (i.e., any alteration from alert and calm) = positive
- Clinical equivalents: drowsy, lethargic, stuporous, or agitated
- Mildly drowsy but arousable = RASS -1 = positive

### Feature 4: Disorganized Thinking
- Assessed using yes/no questions and command testing
- Questions: Will a stone float on water? Are there fish in the sea? Can you hold up 2 fingers? etc.
- Command: "Hold up this many fingers" (hold up 2), then "Now do the same with the other hand"
- Errors ≥ 2 = disorganized thinking positive
- Clinical indicators: disorientation, illogical responses, inability to follow commands

### CAM-ICU Algorithm
- **Positive for delirium** if: Feature 1 AND Feature 2 AND (Feature 3 OR Feature 4) are all positive
- **Negative for delirium** if: above criteria not met

## Interpretation
- **CAM-ICU Positive**: Patient has delirium. Requires urgent evaluation for underlying causes, enhanced monitoring, and delirium management interventions. In the context of elevated acuity scores (e.g., NEWS ≥5), strongly consider escalation to higher level of care.
- **CAM-ICU Negative**: No delirium detected at time of assessment. Continue routine monitoring; reassess if clinical status changes.
- **CAM-ICU Unable to Assess**: Patient is unarousable (RASS -4 or -5). Features 2 (Inattention) and 4 (Disorganized Thinking) cannot be tested. The patient is in a coma/deep sedation state, not delirium per se. Lighten sedation to achieve RASS ≥ -3 before reassessing with CAM-ICU. Continue serial RASS assessments and reassess with full CAM-ICU at least every 8-12 hours once arousable.

## References
- Ely EW, et al. Evaluation of a delirium screening tool in ICU patients: the CAM-ICU. Crit Care Med. 2001;29(7):1370-1379.
- Gusmao-Flores D, et al. The Confusion Assessment Method for the Intensive Care Unit (CAM-ICU): A systematic review. Crit Care. 2012;16(6):R193.

## How to Run
bash
python "Confusion Assessment Method for the ICU (CAM-ICU)/scripts/main.py" --patient_id <PATIENT_ID>
