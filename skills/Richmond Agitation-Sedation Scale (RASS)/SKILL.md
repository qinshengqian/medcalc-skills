---
name: Richmond Agitation-Sedation Scale (RASS)
description: Assesses level of agitation or sedation in critically ill patients using a 10-point scale from +4 (combative) to -5 (unarousable).
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: rass_score
    type: integer
    description: The RASS score ranging from +4 to -5
  - name: rass_term
    type: string
    description: The descriptive term corresponding to the RASS score
  - name: sedation_target
    type: string
    description: Recommended sedation target based on the current RASS score
---

# Richmond Agitation-Sedation Scale (RASS)

## Description
The Richmond Agitation-Sedation Scale (RASS) is a validated, 10-point scale ranging from +4 to -5 used to assess the level of agitation or sedation in critically ill patients. It is the most widely used sedation assessment tool in ICU settings and can be administered in 30-60 seconds using three sequential steps: observation, response to auditory stimulation, and response to physical stimulation.

## Clinical Use Case
- Used for all mechanically ventilated ICU patients at regular intervals
- Guides sedation titration to achieve target sedation levels
- Helps identify patients who are over-sedated or under-sedated
- Essential component of ICU delirium screening protocols (paired with CAM-ICU)
- Used to monitor alcohol withdrawal and agitation in critically ill patients

## Calculation Steps

### RASS Scoring Criteria

| Score | Term | Description |
|-------|------|------------|
| +4 | Combative | Overtly combative, violent, immediate danger to staff |
| +3 | Very agitated | Pulls or removes tube(s) or catheter(s); aggressive behavior |
| +2 | Agitated | Frequent non-purposeful movement; fights ventilator |
| +1 | Restless | Anxious but movements not aggressive or vigorous |
| 0 | Alert and calm | Spontaneously alert, calm |
| -1 | Drowsy | Not fully alert, sustained (>10s) awakening to voice |
| -2 | Light sedation | Briefly (<10s) awakens to voice with eye contact |
| -3 | Moderate sedation | Movement or eye opening to voice but no eye contact |
| -4 | Deep sedation | No response to voice, but movement or eye opening to physical stimulation |
| -5 | Unarousable | No response to voice or physical stimulation |

### Assessment Procedure
1. **Observe patient**: Is the patient alert and calm? (Score 0)
   - Does the patient have restless or agitated behavior? (Score +1 to +4)
2. **Verbal stimulation**: If not alert, call patient's name and say to open eyes and look at speaker
   - Sustained awakening with eye contact >10s? (Score -1)
   - Brief awakening with eye contact <10s? (Score -2)
   - Any movement or eye opening but no eye contact? (Score -3)
3. **Physical stimulation**: If no response to voice, shake shoulder and/or rub sternum
   - Any movement or eye opening? (Score -4)
   - No response? (Score -5)

### Data Extraction from EHR
The script queries the following tables:
- `examination_report`: For documented sedation assessments, behavioral observations, exam findings, and conclusions
- `admission_record`: For clinical context including present illness, chief complaints, and admission diagnosis
- `vital_signs`: For hemodynamic parameters and sympathetic activation assessment
- `laboratory_result`: For ethanol/alcohol/toxicology screening (withdrawal risk context)

### Determination Logic
The script extracts clinical observations from the EHR and maps them to RASS criteria following the proper RASS assessment procedure:

1. **First, determine if the patient is alert or not**: If drowsiness/sedation indicators are present (e.g., "drowsy", "arousable", "drifts off"), the patient is NOT alert and must be scored on the sedation (negative) side of RASS.
2. **If NOT alert (drowsy)**, assess the degree of sedation:
   - Distinguish between brief awakening <10s (RASS -2) vs sustained awakening >10s (RASS -1)
   - Pain behaviors (grimacing, moaning, resistance to care) do NOT change the RASS score — they reflect discomfort, not arousal level
   - "Agitation during care" in a drowsy patient reflects reactive discomfort, not spontaneous agitation
3. **If alert**, assess for agitation (+1 to +4) or calm (0)
4. If no specific indicators are found, use clinical context and fallback logic

## Interpretation
- **RASS +2 to +4**: Patient is agitated; assess for pain, anxiety, or delirium. Target is RASS -2 to 0.
- **RASS 0**: Patient is alert and calm; ideal target for most ICU patients.
- **RASS -1 to -2**: Light sedation; acceptable target for most mechanically ventilated patients.
- **RASS -3 to -5**: Deep sedation; consider reducing sedation unless deep sedation is clinically indicated.

### Recommended Sedation Targets
- Unless deep sedation is indicated, target RASS -2 to 0 (light sedation to alert and calm)
- For patients with RASS +2 to +4: investigate underlying etiology (pain, anxiety, delirium, withdrawal)
- For patients with RASS -3 or less: decrease or modify sedation to achieve RASS -2 to 0

## References
1. Sessler CN, et al. The Richmond Agitation-Sedation Scale: validity and reliability in adult intensive care unit patients. Am J Respir Crit Care Med. 2002;166(10):1338-1344.
2. Ely EW, et al. Monitoring sedation status over time in ICU patients: reliability and validity of the Richmond Agitation-Sedation Scale (RASS). JAMA. 2003;289(22):2983-2991.
3. MDCalc: Richmond Agitation-Sedation Scale (RASS). https://www.mdcalc.com/calc/1872/richmond-agitation-sedation-scale-rass

## How to Run
bash
python "Richmond Agitation-Sedation Scale (RASS)/scripts/main.py" --patient_id <PATIENT_ID>

Replace `<PATIENT_ID>` with the actual patient identifier (e.g., P000385_7d199a0b).