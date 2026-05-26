---
name: ECOG Performance Status
description: Assesses a patient's level of functioning and ability to perform activities of daily living using the Eastern Cooperative Oncology Group (ECOG) scale (0-5).
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier
  - name: clinical_text
    type: string
    description: Clinical notes containing functional status, ambulation ability, self-care capability, and symptom burden
outputs:
  - name: ecog_score
    type: integer
    description: ECOG Performance Status score (0-5)
  - name: ecog_description
    type: string
    description: Description corresponding to the ECOG score
---

# Eastern Cooperative Oncology Group (ECOG) Performance Status

## Description
The ECOG Performance Status scale is a standardized method used to assess how a patient's disease is impacting their daily living abilities. It is widely used in oncology to determine appropriate treatment, assess prognosis, and evaluate clinical trial eligibility.

## Clinical Use Case
Used at diagnosis and throughout treatment to:
- Determine fitness for chemotherapy or other treatments
- Assess prognosis (higher scores correlate with worse outcomes)
- Guide dose modifications and supportive care decisions
- Evaluate clinical trial eligibility

## ECOG Scale

| Score | Description |
|-------|-------------|
| 0 | Fully active, able to carry on all pre-disease performance without restriction |
| 1 | Restricted in physically strenuous activity but ambulatory and able to carry out work of a light or sedentary nature (e.g., light house work, office work) |
| 2 | Ambulatory and capable of all self-care but unable to carry out any work activities; up and about more than 50% of waking hours |
| 3 | Capable of only limited self-care; confined to bed or chair more than 50% of waking hours |
| 4 | Completely disabled; cannot carry on any self-care; totally confined to bed or chair |
| 5 | Dead |

## Calculation Steps
1. Retrieve the patient's admission record and clinical notes from the EHR
2. Extract key functional status indicators:
   - Ability to perform activities of daily living (ADLs)
   - Ambulation status
   - Work capacity
   - Proportion of waking hours spent in bed/resting
   - Self-care capability
3. Map clinical findings to the ECOG scale based on the most restrictive criterion
4. Assign the appropriate ECOG score

## Key Decision Criteria
- **ECOG 0**: No symptoms, fully active, no restrictions
- **ECOG 1**: Symptoms present but can do light/sedentary work; fully ambulatory
- **ECOG 2**: Symptomatic, cannot work but can do all self-care; up >50% of day
- **ECOG 3**: Limited self-care; in bed/chair >50% of day
- **ECOG 4**: No self-care ability; completely bed/chair-bound
- **ECOG 5**: Deceased

## Interpretation
- **ECOG 0-1**: Good performance status; typically eligible for standard treatment regimens
- **ECOG 2**: Intermediate performance status; may still receive treatment but with closer monitoring; may require dose adjustments
- **ECOG 3-4**: Poor performance status; often treated with palliative intent or dose-reduced regimens

## References
1. Oken MM, Creech RH, Tormey DC, et al. Toxicity and response criteria of the Eastern Cooperative Oncology Group. Am J Clin Oncol. 1982;5(6):649-655.
2. NCCN Clinical Practice Guidelines in Oncology.

## How to Run
bash
python ECOG\ Performance\ Status/scripts/main.py --patient_id <PATIENT_ID>
