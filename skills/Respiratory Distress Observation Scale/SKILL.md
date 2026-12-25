---
name: Respiratory Distress Observation Scale (RDOS)
description: Quantifies respiratory distress in patients unable to self-report symptoms, using observable clinical signs.
inputs:
  - name: heart_rate
    type: integer
    description: Heart rate in beats per minute
  - name: respiratory_rate
    type: integer
    description: Respiratory rate in breaths per minute
  - name: restlessness
    type: integer
    description: Nonpurposeful movements - 0=None, 1=Occasional slight movements, 2=Frequent movements
  - name: paradoxical_breathing
    type: integer
    description: Abdomen moves in on inspiration - 0=None, 2=Present
  - name: accessory_muscle_use
    type: integer
    description: Rise in clavicles during inspiration - 0=None, 1=Slight rise, 2=Pronounced rise
  - name: grunting
    type: integer
    description: Guttural sound at end-expiration - 0=None, 2=Present
  - name: nasal_flaring
    type: integer
    description: Involuntary movement of nares - 0=None, 2=Present
  - name: look_of_fear
    type: integer
    description: Eyes wide open, facial muscles tense, brow furrowed, mouth open, teeth together - 0=None, 2=Present
outputs:
  - name: rdos_score
    type: integer
    description: Total RDOS score ranging from 0-16 (though typically reported as 0-10 scale with selected components)
  - name: severity
    type: string
    description: Interpretation of respiratory distress severity
---

# Respiratory Distress Observation Scale (RDOS)

## Description
The Respiratory Distress Observation Scale (RDOS) is a validated observational tool that quantifies respiratory distress in patients who are unable to self-report dyspnea symptoms. It was developed by Dr. Margaret L. Campbell and uses eight observable clinical indicators to produce a composite score.

## Clinical Use Case
RDOS is particularly useful for:
- Patients who are obtunded or have altered mental status
- Patients receiving palliative sedation
- Pediatric patients who cannot verbalize respiratory discomfort
- Intubated or mechanically ventilated patients being assessed for distress
- Any patient unable to self-report dyspnea

## Calculation Steps
The RDOS score is calculated by summing points across eight clinical parameters:

1. **Heart Rate (per minute)**: <90 = 0; 90-109 = 1; ≥110 = 2
2. **Respiratory Rate (per minute)**: ≤18 = 0; 19-30 = 1; >30 = 2
3. **Restlessness** (Nonpurposeful movements): None = 0; Occasional slight = 1; Frequent = 2
4. **Paradoxical Breathing Pattern** (Abdomen moves in on inspiration): None = 0; Present = 2
5. **Accessory Muscle Use** (Rise in clavicles during inspiration): None = 0; Slight rise = 1; Pronounced rise = 2
6. **Grunting at End-Expiration** (Guttural sound): None = 0; Present = 2
7. **Nasal Flaring** (Involuntary movement of nares): None = 0; Present = 2
8. **Look of Fear** (Eyes wide, facial muscles tense, brow furrowed, mouth open, teeth together): None = 0; Present = 2

Total score ranges from 0 to 16.

## Interpretation
- **Score < 3**: No significant respiratory distress
- **Score ≥ 3**: Indicates respiratory distress; consider intervention
- **Score ≥ 4**: Best cutoff for identifying moderate to severe dyspnea (per most recent validation study)

### Management
For scores ≥4, consider treatments to support the work of breathing and enhance comfort, such as:
- Opioid therapy
- Supplemental oxygen
- Nonpharmacologic interventions

## How to Run
bash
python "Respiratory Distress Observation Scale/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Campbell ML. Respiratory Distress Observation Scale (RDOS). Developed 2008.
- MDCalc: https://www.mdcalc.com/calc/10628/respiratory-distress-observation-scale
- Most recent validation study recommends RDOS ≥4 as optimal cutoff for moderate-to-severe dyspnea.