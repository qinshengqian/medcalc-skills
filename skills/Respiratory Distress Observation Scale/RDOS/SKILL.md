---
name: Respiratory Distress Observation Scale (RDOS)
description: Quantifies respiratory distress in patients unable to self-report symptoms using observable clinical signs.
inputs:
  - name: heart_rate
    type: integer
    description: Heart rate in beats per minute
  - name: respiratory_rate
    type: integer
    description: Respiratory rate in breaths per minute
  - name: restlessness
    type: integer
    description: 0=None, 1=Occasional slight movements, 2=Frequent nonpurposeful movements
  - name: paradoxical_breathing
    type: integer
    description: 0=Absent, 2=Present (abdomen moves in on inspiration)
  - name: accessory_muscle_use
    type: integer
    description: 0=None, 1=Slight rise in clavicles, 2=Pronounced rise in clavicles during inspiration
  - name: grunting
    type: integer
    description: 0=Absent, 2=Present (guttural sound at end-expiration)
  - name: nasal_flaring
    type: integer
    description: 0=Absent, 2=Present (involuntary movement of nares)
  - name: look_of_fear
    type: integer
    description: 0=Absent, 2=Present (eyes wide open, facial muscles tense, brow furrowed, mouth open, teeth together)
outputs:
  - name: rdos_score
    type: integer
    description: Total RDOS score (0-16), with higher scores indicating more severe respiratory distress
  - name: severity
    type: string
    description: Classification of distress severity based on score
---

# Respiratory Distress Observation Scale (RDOS)

## Description
The Respiratory Distress Observation Scale (RDOS) is a validated observational tool that quantifies respiratory distress in patients who are unable to self-report dyspnea symptoms. It uses eight observable clinical parameters to produce a composite score reflecting the severity of respiratory distress.

## Clinical Use Case
The RDOS is particularly useful for:
- Patients with altered mental status who cannot report breathlessness
- Pediatric patients with respiratory distress
- Palliative care patients during sedation
- Intubated or obtunded patients requiring objective distress assessment

## Calculation Steps
1. **Heart Rate**: <90 bpm = 0; 90-109 bpm = 1; ≥110 bpm = 2
2. **Respiratory Rate**: ≤18 breaths/min = 0; 19-30 breaths/min = 1; >30 breaths/min = 2
3. **Restlessness**: None = 0; Occasional slight movements = 1; Frequent nonpurposeful movements = 2
4. **Paradoxical Breathing**: Absent = 0; Present = 2
5. **Accessory Muscle Use**: None = 0; Slight rise in clavicles = 1; Pronounced rise = 2
6. **Grunting**: Absent = 0; Present = 2
7. **Nasal Flaring**: Absent = 0; Present = 2
8. **Look of Fear**: Absent = 0; Present = 2

Sum all component scores to obtain the total RDOS score (range 0-16).

## Interpretation
- **Score 0-2**: No significant respiratory distress
- **Score 3**: Borderline – monitor closely
- **Score ≥4**: Clinically significant respiratory distress; consider interventions to support work of breathing and enhance comfort (e.g., opioid therapy, supplemental oxygen, nonpharmacologic interventions)
- **Score ≥8**: Severe respiratory distress requiring urgent intervention

## References
- Campbell ML. Respiratory distress: a model for assessment and management. In: Hospice Nursing: A Guide to Practice. 2008.
- Campbell ML, Templin T, Walch J. A Respiratory Distress Observation Scale for patients unable to self-report dyspnea. J Palliat Med. 2010;13(3):285-290.

## How to Run
bash
python "Respiratory Distress Observation Scale/RDOS/scripts/main.py" --patient_id <PATIENT_ID>
