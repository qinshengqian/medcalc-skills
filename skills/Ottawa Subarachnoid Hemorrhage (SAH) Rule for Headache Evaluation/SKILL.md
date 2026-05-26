---
name: Ottawa Subarachnoid Hemorrhage (SAH) Rule for Headache Evaluation
description: Clinical decision rule to rule out subarachnoid hemorrhage in patients presenting with new severe atraumatic headache peaking within 1 hour.
inputs:
  - name: age
    type: integer
    description: Patient age in years
  - name: neck_pain_or_stiffness
    type: boolean
    description: Whether the patient has neck pain or stiffness
  - name: witnessed_loss_of_consciousness
    type: boolean
    description: Whether there was a witnessed loss of consciousness
  - name: onset_during_exertion
    type: boolean
    description: Whether the headache onset occurred during exertion
  - name: thunderclap_headache
    type: boolean
    description: Whether the headache is a thunderclap headache (instantly peaking pain)
  - name: limited_neck_flexion
    type: boolean
    description: Whether there is limited neck flexion on examination
outputs:
  - name: score
    type: integer
    description: Total Ottawa SAH Rule score (0-6)
  - name: interpretation
    type: string
    description: Clinical interpretation of the score
---

# Ottawa Subarachnoid Hemorrhage (SAH) Rule for Headache Evaluation

## Description
The Ottawa SAH Rule is a clinical decision rule designed to rule out subarachnoid hemorrhage (SAH) in patients presenting to the emergency department with a new severe atraumatic headache reaching maximum intensity within 1 hour. The rule is 100% sensitive for SAH in its validation studies.

## Clinical Use Case
This rule should be applied to alert patients ≥15 years old presenting with a new severe nontraumatic headache that reaches maximum intensity within 1 hour. It helps clinicians decide which patients require further workup (CT head, lumbar puncture, CTA) for SAH.

### Inclusion Criteria
- Alert patients ≥15 years old
- New severe atraumatic headache
- Maximum intensity reached within 1 hour

### Exclusion Criteria (Do NOT use in)
- Patients with new neurologic deficits
- Prior aneurysm
- Prior SAH
- Known brain tumors
- Chronic recurrent headaches (≥3 headaches of the same character and intensity for >6 months)

## Calculation Steps
1. Assess each of the 6 criteria:
   - Age ≥40 years (+1)
   - Neck pain or stiffness (+1)
   - Witnessed loss of consciousness (+1)
   - Onset during exertion (+1)
   - Thunderclap headache (instantly peaking pain) (+1)
   - Limited neck flexion on examination (+1)
2. Sum the points for a total score (range: 0-6)
3. If score ≥1: SAH cannot be ruled out; further evaluation required
4. If score = 0: SAH may be ruled out in low-risk patients

## Interpretation
- **Score ≥ 1 (Positive)**: Subarachnoid hemorrhage cannot be ruled out. Further evaluation (non-contrast CT head, consider lumbar puncture and/or CTA) is required.
- **Score = 0 (Negative)**: Subarachnoid hemorrhage may be ruled out. The Ottawa SAH Rule was 100% sensitive for SAH in its validation study.

### Management Recommendations
- For patients with any positive criteria: Begin workup with non-contrast CT head. Consider LP and/or CTA if clinical suspicion remains.
- Non-contrast CT within 6 hours of headache onset is sufficient to rule out SAH in most patients.
- If high-risk, perform LP. If no xanthochromia and tube 4 WBC <2,000 × 10⁶/L, SAH is ruled out unless ultra high risk.
- For ultra high-risk patients, CTA can evaluate for cerebral aneurysm.
- Neurology and neurosurgical consultation should be obtained for suspected or confirmed SAH.

## How to Run
To execute this skill for a specific patient, run:
bash
python "Ottawa Subarachnoid Hemorrhage (SAH) Rule for Headache Evaluation/scripts/main.py" --patient_id <PATIENT_ID>


Example:
bash
python "Ottawa Subarachnoid Hemorrhage (SAH) Rule for Headache Evaluation/scripts/main.py" --patient_id P000800_e3a5d836


## References
- Perry JJ, Stiell IG, Sivilotti MLA, et al. Clinical decision rules to rule out subarachnoid hemorrhage for acute headache. JAMA. 2013;310(12):1248-1255. doi:10.1001/jama.2013.278018
- Perry JJ, Stiell IG, Sivilotti MLA, et al. Prospective Implementation of the Ottawa Subarachnoid Hemorrhage Rule. Stroke. 2020;51:424-430.
- MDCalc: Ottawa Subarachnoid Hemorrhage (SAH) Rule for Headache Evaluation. https://www.mdcalc.com/calc/3875/