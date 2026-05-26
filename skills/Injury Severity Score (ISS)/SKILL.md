---
name: Injury Severity Score (ISS)
description: Calculates the Injury Severity Score (ISS) to quantify overall anatomic injury burden in trauma patients based on the Abbreviated Injury Scale (AIS) scores across six body regions.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: iss
    type: integer
    description: The Injury Severity Score, ranging from 0 to 75
  - name: ais_by_region
    type: object
    description: Dictionary mapping each ISS body region to its highest AIS score
  - name: top_three_ais
    type: list
    description: The three highest AIS scores used in ISS calculation
---

# Injury Severity Score (ISS)

## Description
The Injury Severity Score (ISS) is an anatomical scoring system that provides an overall score for patients with multiple injuries. Each injury is assigned an Abbreviated Injury Scale (AIS) score and is allocated to one of six body regions. The ISS is the sum of the squares of the highest AIS scores in the three most severely injured body regions.

## Clinical Use Case
The ISS is used to:
- Quantify the overall anatomic severity of injury in polytrauma patients
- Guide triage and resource allocation in mass-casualty situations
- Support decisions about damage-control surgery vs. definitive management
- Estimate mortality risk and inform prognostication
- Prioritize evacuation and operative scheduling

## Calculation Steps
1. **Retrieve patient data**: Query the EHR database for all diagnoses, imaging findings, and clinical documentation for the given patient_id.
2. **Detect multi-patient scenario**: If diagnosis names contain patient tags like (A1), (A2), (P1), etc., the script automatically separates injuries by patient tag and calculates ISS individually for each. Untagged admission/exam data is excluded in multi-patient mode to avoid composite confusion.
3. **Classify injuries by ISS body region**: Assign each injury to one of the six ISS body regions:
   - Head and Neck (including cervical spine)
   - Face (including facial bones, nose, mouth, eyes, ears)
   - Chest (including thoracic spine and diaphragm)
   - Abdomen (including abdominal organs and lumbar spine)
   - Extremity (including pelvis and limbs)
   - External (including burns, lacerations, and soft-tissue injuries not classified elsewhere)
   - **Multi-region injuries** (e.g., 'thoracoabdominal', 'chest and abdomen') are automatically split into both applicable regions with separate AIS scores.
4. **Assign AIS scores**: For each body region, determine the highest AIS score based on the most severe injury in that region:
   - AIS 1: Minor (e.g., scalp laceration, abrasion, minor contusion)
   - AIS 2: Moderate (e.g., closed simple fracture, facial laceration, partial-thickness burns <20%)
   - AIS 3: Serious (e.g., hemopneumothorax, pulmonary contusion, penetrating neck injury, open/comminuted long-bone fracture, femoral shaft fracture, intra-abdominal free fluid, partial-thickness burns 20-40%)
   - AIS 4: Severe (e.g., pelvic ring disruption/open-book pelvis, massive hemothorax, confirmed severe organ laceration, severe TBI with GCS 6-8, penetrating abdominal injury with hemorrhagic shock)
   - AIS 5: Critical (e.g., flail chest, traumatic amputation above knee)
   - AIS 6: Unsurvivable (e.g., aortic transection, massive crush bilateral)
5. **Calculate ISS**: ISS = sum of the squares of the three highest AIS scores from different body regions.
   - If any body region has AIS = 6, ISS automatically equals 75.
   - ISS range: 0–75.

## Interpretation
| ISS Range | Severity | Mortality Risk |
|-----------|----------|----------------|
| 1–8       | Minor    | Very low       |
| 9–15      | Moderate | Low            |
| 16–24     | Serious  | Moderate       |
| 25–49     | Severe   | High           |
| 50–74     | Critical | Very high      |
| 75        | Unsurvivable | Fatal      |

**ISS ≥ 16** indicates major trauma. **ISS ≥ 25** is associated with significantly increased mortality and typically warrants highest-priority surgical intervention and aggressive resuscitation.

## References
- Baker SP, O'Neill B, Haddon W Jr, Long WB. The Injury Severity Score: a method for describing patients with multiple injuries and evaluating emergency care. J Trauma. 1974;14(3):187-196.
- Association for the Advancement of Automotive Medicine. Abbreviated Injury Scale (AIS) 2005/2008.
- MDCalc: Injury Severity Score (ISS). https://www.mdcalc.com/calc/1239/injury-severity-score-iss

## How to Run
bash
python "Injury Severity Score (ISS)/scripts/main.py" --patient_id <PATIENT_ID>
