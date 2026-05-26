---
name: Hunt & Hess Classification of Subarachnoid Hemorrhage
description: Grades the clinical severity of subarachnoid hemorrhage based on patient's level of consciousness, presence of focal deficits, and other neurological findings at presentation.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: hunt_hess_grade
    type: integer
    description: Hunt & Hess grade from 1 to 5
  - name: hunt_hess_description
    type: string
    description: Clinical description corresponding to the grade
  - name: mortality_risk
    type: string
    description: Estimated mortality risk associated with the grade
---

# Hunt & Hess Classification of Subarachnoid Hemorrhage

## Description
The Hunt & Hess scale is a clinical grading system used to classify the severity of subarachnoid hemorrhage (SAH) based on the patient's presenting neurological status. It was developed to predict outcomes and guide management decisions in patients with aneurysmal SAH.

## Clinical Use Case
This scale is applied at the time of initial clinical evaluation of a patient with confirmed or suspected SAH. It helps:
- Estimate prognosis and mortality risk
- Guide urgency of aneurysm-securing interventions
- Determine intensity of neurocritical care monitoring
- Serve as a baseline for tracking clinical changes

## Calculation Steps
The Hunt & Hess grade is determined by matching the patient's clinical presentation to one of five categories:

| Grade | Criteria |
|-------|----------|
| 1 | Asymptomatic, or mild headache and slight nuchal rigidity |
| 2 | Moderate to severe headache, nuchal rigidity, no neurological deficit other than cranial nerve palsy |
| 3 | Drowsiness/confusion, mild focal neurological deficit |
| 4 | Stupor, moderate to severe hemiparesis |
| 5 | Deep coma, decerebrate posturing, moribund appearance |

### Grading Logic:
1. Assess level of consciousness: alert → drowsy/confused → stupor → deep coma
2. Identify focal neurological deficits: none → cranial nerve palsy only → mild deficit → moderate-severe hemiparesis → decerebrate posturing
3. Determine the highest grade whose criteria the patient meets
4. If a patient has features spanning multiple grades, the more severe grade is assigned

## Interpretation

| Grade | Clinical Description | Approximate Mortality |
|-------|---------------------|---------------------|
| 1 | Minimal symptoms | 1-5% |
| 2 | Moderate headache, no focal deficit | 2-10% |
| 3 | Drowsy, mild focal deficit | 10-25% |
| 4 | Stupor, moderate-severe hemiparesis | 30-50% |
| 5 | Deep coma, decerebrate | 50-80% |

Grade 4-5 patients require emergent neurocritical care, aggressive ICP management, and expedited aneurysm securing (clipping or coiling).

## How to Run
bash
python "Hunt & Hess Classification of Subarachnoid Hemorrhage/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Hunt WE, Hess RM. Surgical risk as related to time of intervention in the repair of intracranial aneurysms. J Neurosurg. 1968;28(1):14-20.
- Rosen DS, Macdonald RL. Subarachnoid hemorrhage grading scales: a systematic review. Neurocrit Care. 2005;2(2):110-118.