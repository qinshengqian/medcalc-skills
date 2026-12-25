---
name: Pediatric Trauma Score (PTS)
description: Stratifies injury severity in pediatric trauma patients across six parameters (weight, airway, systolic blood pressure, consciousness, wound type, skeletal injury) to determine need for transport to a pediatric-capable trauma center.
inputs:
  - name: weight_category
    type: string
    description: "Weight category: '>20 kg' (+2), '10-20 kg' (+1), '<10 kg' (-1)"
  - name: airway_status
    type: string
    description: "Airway status: 'Normal/Patent' (+2), 'Maintainable' (+1), 'Unmaintainable' (-1)"
  - name: systolic_bp
    type: integer
    description: "Systolic blood pressure in mmHg: >=90 (+2), 50-89 (+1), <50 (-1)"
  - name: consciousness
    type: string
    description: "Consciousness level: 'Awake/Alert' (+2), 'Obtunded' (+1), 'Comatose' (-1)"
  - name: wound_type
    type: string
    description: "Wound type: 'None/Minor' (+2), 'Major/Closed' (+1), 'Penetrating/Open' (-1)"
  - name: skeletal_injury
    type: string
    description: "Skeletal injury: 'None' (+2), 'Closed fracture' (+1), 'Open/Multiple fractures' (-1)"
outputs:
  - name: pts_total
    type: integer
    description: "Total Pediatric Trauma Score ranging from -6 to +12. PTS > 8 suggests likely survival; PTS ≤ 8 indicates significant mortality risk; PTS ≤ 0 indicates very high mortality."
---

# Pediatric Trauma Score (PTS)

## Description
The Pediatric Trauma Score (PTS) is a validated scoring system used to rapidly assess injury severity in pediatric trauma patients. It evaluates six clinical parameters, each scored from -1 to +2, yielding a total score range of -6 to +12.

## Clinical Use Case
- Rapid triage of pediatric trauma patients in mass casualty or emergency settings
- Determining need for immediate transport to a pediatric-capable trauma center
- Stratifying injury severity to guide resuscitation priorities
- Used for children age 0-14 years

## Calculation Steps

Each of the 6 parameters is scored as follows:

| Parameter | +2 | +1 | -1 |
|-----------|-----|-----|-----|
| Weight (kg) | >20 | 10-20 | <10 |
| Airway | Normal/Patent | Maintainable | Unmaintainable |
| Systolic BP (mmHg) | ≥90 | 50-89 | <50 |
| Consciousness | Awake | Obtunded | Comatose |
| Wound Type | None/Minor | Major/Closed | Penetrating/Open |
| Skeletal Injury | None | Closed fracture | Open/Multiple fractures |

**PTS = Sum of all 6 component scores**

## Interpretation
- **PTS > 8**: Low mortality risk; likely survival
- **PTS 1-8**: Significant mortality risk; requires trauma center care
- **PTS ≤ 0**: Very high mortality risk; critical, requires immediate pediatric trauma center

## References
- Tepas JJ III, Mollitt DL, Talbert JL, Bryant M. The pediatric trauma score as a predictor of injury severity in the injured child. J Pediatr Surg. 1987;22(1):14-18.
- Tepas JJ III, Ramenofsky ML, Mollitt DL, et al. The Pediatric Trauma Score as a predictor of injury severity. Pediatr Emerg Care. 1988;4:267-271.

## How to Run
bash
python "Pediatric Trauma Score (PTS)/scripts/main.py" --patient_id <PATIENT_ID>


