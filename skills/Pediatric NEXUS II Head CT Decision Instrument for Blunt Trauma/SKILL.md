---
name: Pediatric NEXUS II Head CT Decision Instrument for Blunt Trauma
description: Predicts need for head CT after pediatric blunt head injury in patients <18 years old.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: nexus_ii_result
    type: string
    description: "Positive (Head CT indicated) or Negative (Head CT not necessary)"
  - name: skull_fracture
    type: boolean
    description: Evidence of skull fracture (periorbital/periauricular ecchymoses, hemotympanum, CSF leak, palpable step-off, stellate laceration)
  - name: scalp_hematoma
    type: boolean
    description: Scalp hematoma involving calvarium (not face/neck only)
  - name: neurologic_deficit
    type: boolean
    description: Any abnormal neurologic finding on detailed exam
  - name: abnormal_alertness
    type: boolean
    description: Abnormal level of alertness (e.g., GCS ≤14, delayed response, excessive somnolence, disorientation)
  - name: abnormal_behavior
    type: boolean
    description: Inappropriate action (excessive agitation, inconsolability, violent activity)
  - name: persistent_vomiting
    type: boolean
    description: Recurrent projectile or forceful emesis (>1 episode) after trauma
  - name: coagulopathy
    type: boolean
    description: Any clotting impairment (hemophilia, anticoagulant medications, hepatic insufficiency)
---

# Pediatric NEXUS II Head CT Decision Instrument for Blunt Trauma

## Description
The Pediatric NEXUS II Head CT Decision Instrument is a clinical decision rule that predicts the need for head CT after pediatric blunt head injury. It identifies children <18 years old who are at risk for clinically significant intracranial injury following blunt trauma within the past 24 hours. If any one of the seven criteria is met, head CT is recommended.

## Clinical Use Case
Use in pediatric patients (<18 years old) who have sustained blunt head trauma within the past 24 hours and in whom head CT is being considered. The instrument helps clinicians systematically determine whether neuroimaging is warranted.

Note: PECARN is recommended over NEXUS II as it is the most widely validated rule for pediatric head trauma.

## Calculation Steps
1. Confirm patient age <18 years and blunt head trauma within 24 hours.
2. Evaluate each of the 7 criteria:
   - **Evidence of skull fracture**: periorbital/periauricular ecchymoses, hemotympanum, CSF leak, palpable step-off, stellate laceration
   - **Scalp hematoma**: hematomas involving the calvarium (not face/neck only)
   - **Neurologic deficit**: any abnormal neurologic finding on detailed exam
   - **Abnormal level of alertness**: GCS ≤14, delayed/inappropriate response, excessive somnolence, disorientation, inability to remember 3 objects at 5 min, perseverating speech
   - **Abnormal behavior**: excessive agitation, inconsolability, refusal to cooperate, lack of affective response, violent activity
   - **Persistent vomiting**: recurrent projectile/forceful emesis (>1 episode) after trauma
   - **Coagulopathy**: hemophilia, anticoagulant use (Coumadin, heparin, aspirin), hepatic insufficiency
3. If ANY criterion is met → **Positive** (Head CT indicated).
4. If NO criteria are met → **Negative** (Head CT not necessary; 100% sensitive for findings requiring neurosurgical intervention).

## Interpretation
- **Positive**: At least one criterion met → head CT is recommended. The patient may or may not have intracranial hemorrhage, but the risk warrants imaging.
- **Negative**: No criteria met → CT not necessary. The instrument is 100% sensitive for findings requiring neurosurgical intervention in the derivation population.

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>


## References
- Mower WR, et al. Validation of the NEXUS II Head Computed Tomography Decision Instrument. J Emerg Med. 2017.
- Gupta M, et al. Validation of the Pediatric NEXUS II Head Computed Tomography Decision Instrument. Acad Emerg Med. 2018.
- https://www.mdcalc.com/calc/10078/pediatric-nexus-ii-head-ct-decision-instrument-blunt-trauma