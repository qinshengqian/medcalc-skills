---
name: NEXUS Criteria for C-Spine Imaging
description: Clinical decision rule to determine whether cervical spine imaging (X-ray, CT, or MRI) is required for trauma patients. Patients who meet ALL five NEXUS low-risk criteria can be safely cleared without imaging.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: midline_tenderness
    type: string
    description: Whether the patient has posterior midline cervical spine tenderness (Yes/No)
  - name: focal_neurologic_deficit
    type: string
    description: Whether the patient has a focal neurologic deficit (Yes/No)
  - name: altered_alertness
    type: string
    description: Whether the patient has an altered level of alertness (Yes/No)
  - name: intoxication
    type: string
    description: Whether there is evidence of intoxication (Yes/No)
  - name: painful_distracting_injury
    type: string
    description: Whether the patient has a painful distracting injury (Yes/No)
  - name: nEXUS_criteria_met
    type: string
    description: Whether ALL five NEXUS low-risk criteria are met (Yes/No)
  - name: imaging_required
    type: string
    description: Whether cervical spine imaging is required (Yes/No)
---

# NEXUS Criteria for C-Spine Imaging

## Description
The NEXUS (National Emergency X-Radiography Utilization Study) Criteria is a clinical decision rule used to determine whether cervical spine imaging is necessary in trauma patients. A patient who meets ALL five low-risk criteria can be safely cleared clinically without the need for radiographic imaging.

## Clinical Use Case
Used in the emergency department for trauma patients to determine if cervical spine imaging (X-ray, CT, or MRI) can be safely omitted. This helps reduce unnecessary radiation exposure, healthcare costs, and ED length of stay.

## Calculation Steps
The NEXUS criteria evaluate five clinical findings. A patient must meet ALL five to be classified as low-risk:

1. **No posterior midline cervical spine tenderness**: Absence of tenderness on palpation of the posterior midline of the cervical spine (from the nuchal ridge to the prominence of the T1 spinous process)
2. **No focal neurologic deficit**: Absence of any focal neurologic findings (motor, sensory, or reflex abnormalities)
3. **Normal level of alertness**: GCS of 15, awake, alert, and oriented; no Glasgow Coma Scale < 15
4. **No evidence of intoxication**: No clinical evidence of intoxication (alcohol or drugs) that could impair assessment
5. **No painful distracting injuries**: No injuries that are sufficiently painful to potentially distract the patient from cervical spine discomfort (e.g., long bone fractures, visceral injuries, large lacerations, burns, thoracolumbar spine fractures)

If ANY criterion is NOT met, the patient is NOT low-risk and imaging IS required.

## Interpretation
- **All 5 criteria met (low-risk)**: Cervical spine imaging can be safely omitted. The patient can be clinically cleared.
- **Any criterion not met**: Cervical spine imaging IS required. The patient cannot be cleared without imaging.

## References
- Hoffman JR, Mower WR, Wolfson AB, Todd KH, Zucker MI. Validity of a set of clinical criteria to rule out injury to the cervical spine in patients with blunt trauma. National Emergency X-Radiography Utilization Study Group. N Engl J Med. 2000;343(2):94-99.
- MDCalc: NEXUS Criteria for C-Spine Imaging

## How to Run

python "NEXUS Criteria for C-Spine Imaging/scripts/main.py" --patient_id <PATIENT_ID>
