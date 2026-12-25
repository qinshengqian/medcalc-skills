---
name: Behavioral Activity Rating Scale (BARS)
description: A single-item 7-point observational scale to assess agitation severity in emergency and psychiatric settings based on observed patient behavior.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: bars_score
    type: integer
    description: The BARS score from 1 to 7 indicating the patient's current level of behavioral activity
  - name: bars_category
    type: string
    description: The behavioral category description corresponding to the assigned score
  - name: interpretation
    type: string
    description: Clinical interpretation and recommended management based on the BARS score
---

# Behavioral Activity Rating Scale (BARS)

## Description
The Behavioral Activity Rating Scale (BARS) is a validated single-item, 7-point observational scale designed to assess the severity of agitation in patients in emergency care and psychiatric settings. It was created by Swift et al. (2002) to provide a simple, reliable measure of behavioral activity that can be used by any clinical team member at the bedside.

## Clinical Use Case
BARS is used to:
- Screen for agitation in emergency departments and psychiatric settings
- Monitor response to de-escalation or pharmacologic interventions over time
- Guide clinical decision-making regarding the need for verbal de-escalation, pharmacologic intervention, or physical restraints
- Serve as a vital sign for agitation that can be reassessed at multiple time points

## Calculation Steps
The BARS score is assigned based on a single clinical observation of the patient's behavior, using the following 7-point scale:

| Score | Behavioral Category |
|-------|-------------------|
| 1 | Difficult or unable to rouse |
| 2 | Asleep but responds to verbal or physical contact |
| 3 | Drowsy, appears sedated |
| 4 | Quiet and awake (normal level of activity) |
| 5 | Signs of overt (physical or verbal) activity, calms down with instruction |
| 6 | Extremely or continuously active, not requiring restraint |
| 7 | Violent, requires restraint |

The script extracts behavioral observations from the patient's EHR data (admission records, examination reports, clinical notes) and uses keyword-based pattern matching to determine the most appropriate BARS score.

## Interpretation
- **BARS 1-3**: Sedation range. Additional medical workup may be needed to identify causes of decreased responsiveness.
- **BARS 4**: Normal behavioral activity. No intervention needed.
- **BARS 5-6**: Agitation range. Verbal de-escalation or other behavioral interventions should be attempted before resorting to chemical or physical restraints.
- **BARS 7**: Severe agitation/violence. Patient likely requires pharmacologic intervention and/or physical restraints. May require additional medical workup.

## Critical Actions
- Attempt verbal de-escalation with patients scoring BARS 5-6 before resorting to chemical or physical restraints.
- Broaden the differential diagnosis to include possible medical causes of sedation or agitation in patients scoring BARS 1-3 or 7.
- Patients scoring BARS 1 require close monitoring regardless of the etiology of their behavioral state.

## References
- Swift RH, Harrigan EP, Cappelleri JC, Kramer D, Chandler LP. Validation of the behavioural activity rating scale (BARS): a novel measure of activity in agitated patients. J Psychiatr Res. 2002;36(2):87-95.
- Nordstrom K, Zun LS, Wilson MP, et al. Medical evaluation and triage of the agitated patient: consensus statement of the American Association for Emergency Psychiatry Project BETA Medical Evaluation Workgroup. West J Emerg Med. 2012;13(1):3-10.

## How to Run
bash
python "Behavioral Activity Rating Scale (BARS)/scripts/main.py" --patient_id <PATIENT_ID>

Replace `<PATIENT_ID>` with the actual patient identifier (e.g., P000841_269cc016).