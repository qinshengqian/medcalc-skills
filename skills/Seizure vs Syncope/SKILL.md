---
name: Seizure vs Syncope
description: Differentiates seizure from syncope as the cause of loss of consciousness using the validated 9-question historical criteria from Sheldon et al. (2002)
inputs:
  - name: cut_tongue
    type: boolean
    description: At times does the patient wake with a cut tongue after spells?
  - name: deja_vu
    type: boolean
    description: At times does the patient have a sense of deja vu or jamais vu before spells?
  - name: emotional_stress
    type: boolean
    description: At times is emotional stress associated with losing consciousness?
  - name: head_turning
    type: boolean
    description: Has anyone ever noted the patient's head turning during a spell?
  - name: unresponsiveness_or_jerking
    type: boolean
    description: Has anyone ever noted unresponsiveness, unusual posturing, or jerking limbs during spells, or no memory of spells afterwards?
  - name: post_spell_confusion
    type: boolean
    description: Has anyone ever noted that the patient is confused after a spell?
  - name: lightheaded_spells
    type: boolean
    description: Has the patient ever had lightheaded spells?
  - name: sweating_before_spells
    type: boolean
    description: At times does the patient sweat before spells?
  - name: prolonged_standing
    type: boolean
    description: Is prolonged sitting or standing associated with the patient's spells?
outputs:
  - name: seizure_vs_syncope_score
    type: integer
    description: Total score; positive favors seizure, negative favors syncope, zero is indeterminate
---

# Seizure vs Syncope

## Description
The Seizure vs Syncope score (Sheldon et al., 2002) is a validated clinical decision tool that uses 9 historical criteria to differentiate seizure from syncope as the cause of loss of consciousness. It achieved 94% sensitivity and specificity in the derivation study.

## Clinical Use Case
Use this calculator when a patient presents with transient loss of consciousness and the differential diagnosis includes both seizure and syncope. It is particularly useful in the emergency department setting where rapid differentiation is needed.

## Calculation Steps
1. Assess each of the 9 historical criteria based on patient/family interview and medical records.
2. For questions 1–6 (seizure predictors), add +1 for each positive response.
3. For questions 7–9 (syncope predictors), subtract -1 for each positive response.
4. Sum the scores to obtain the total Seizure vs Syncope score.
5. Interpret: positive score → seizure favored; negative score → syncope favored; zero → indeterminate.

## Interpretation
- **Score > 0**: Features favor seizure as the cause of the event
- **Score < 0**: Features favor syncope as the cause of the event
- **Score = 0**: Indeterminate; neither seizure nor syncope is strongly favored by historical criteria alone

## Limitations
- The original study excluded patients with more than one diagnosis.
- EEG was performed after the event (not during), so patients with normal interictal EEGs could not be diagnosed with seizure.
- This tool applies to episodes involving loss of consciousness; it is less applicable to focal neurologic deficits without LOC (e.g., stroke).

## References
Sheldon R, Rose S, Ritchie D, Connolly SJ, Koshman ML, Lee MA, Frenneaux M, Fisher M, Murphy W. Historical criteria that distinguish syncope from seizures. Journal of the American College of Cardiology. 2002;40(1):142-8.

## How to Run

python "Seizure vs Syncope/scripts/main.py" --patient_id <PATIENT_ID>
