---
name: qSOFA (Quick SOFA) Score for Sepsis
description: Rapid bedside assessment for identifying patients with suspected infection who are at risk for poor outcomes (in-hospital mortality). A score ≥2 identifies high risk.
inputs:
  - name: respiratory_rate
    type: integer
    description: Respiratory rate in breaths per minute. Score +1 if ≥22.
  - name: gcs
    type: integer
    description: Glasgow Coma Scale score. Score +1 if <15 (altered mentation).
  - name: systolic_bp
    type: integer
    description: Systolic blood pressure in mmHg. Score +1 if ≤100.
outputs:
  - name: qsofa_score
    type: integer
    description: Total qSOFA score ranging from 0-3. Score ≥2 indicates high risk of poor outcome.
  - name: interpretation
    type: string
    description: Clinical interpretation of the score.
---

# qSOFA (Quick SOFA) Score for Sepsis

## Description
The qSOFA (quick Sequential Organ Failure Assessment) score is a simplified bedside tool used to identify patients with suspected infection who are at greater risk for a poor outcome (in-hospital mortality ≥10%). It was introduced in the Sepsis-3 consensus definitions as a prompt to consider sepsis in patients outside the ICU.

## Clinical Use Case
- Rapid bedside screening for sepsis risk in patients with suspected infection
- Use in non-ICU settings to identify patients who may need escalation of care
- Helps identify patients who warrant further evaluation, including formal SOFA scoring and consideration of ICU admission

## Calculation Steps
1. **Respiratory Rate ≥ 22 breaths/min**: Assign 1 point if the patient's respiratory rate is 22 or higher
2. **Altered Mentation (GCS < 15)**: Assign 1 point if the Glasgow Coma Scale score is less than 15
3. **Systolic Blood Pressure ≤ 100 mmHg**: Assign 1 point if systolic BP is 100 mmHg or lower
4. **Total Score**: Sum all points (range 0-3)

## Interpretation
| Score | Risk Category | Interpretation |
|-------|--------------|----------------|
| 0 | Low | Low risk of poor outcome. Continue monitoring. |
| 1 | Intermediate | Intermediate risk. Consider further assessment. |
| 2-3 | High | High risk of poor outcome (≥10% mortality). Consistent with sepsis. Escalate care and resuscitation efforts. |

**A qSOFA score ≥ 2** in a patient with suspected infection should prompt:
- Assessment for organ dysfunction (formal SOFA score)
- Consideration of ICU admission
- Initiation of sepsis bundle (blood cultures, broad-spectrum antibiotics, fluid resuscitation, lactate measurement)

## Data Sources
- Respiratory rate: `vital_signs.breathe` field
- Systolic blood pressure: `vital_signs.systolic_pressure` field
- GCS/Altered Mentation (checked in order, first match used):
  1. `admission_record.physical_examination` or `admission_record.intact_physical_examination` field
  2. `examination_report.medical_history`, `examination_report.exam_findings`, or `examination_report.exam_conclusion` field (fallback)
  - First attempts to parse numeric GCS value from text (e.g., "GCS 13", "Glasgow Coma Scale 14")
  - If no numeric GCS found, scans for text-based altered mentation keywords (e.g., "disoriented", "confused", "confusion", "obtunded", "lethargic", "delirious", "unresponsive", etc.) to infer GCS < 15

## How to Run
bash
python "qSOFA (Quick SOFA) Score for Sepsis/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Seymour CW, Gesten F, Prescott HC, et al. Time to Treatment and Mortality during Mandated Emergency Care for Sepsis. N Engl J Med. 2017;376(23):2235-2244.
- Singer M, Deutschman CS, Seymour CW, et al. The Third International Consensus Definitions for Sepsis and Septic Shock (Sepsis-3). JAMA. 2016;315(8):801-810.
