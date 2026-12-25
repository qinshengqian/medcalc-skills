---
name: Eastern Cooperative Oncology Group (ECOG) Performance Status
description: Assesses a patient's level of functioning and ability to perform activities of daily living on a scale of 0-5, used to determine treatment prognosis and eligibility.
inputs:
  - name: patient_id
    type: string
    description: The unique identifier for the patient whose ECOG performance status is being assessed.
outputs:
  - name: ecog_score
    type: integer
    description: The ECOG Performance Status score (0-5).
  - name: ecog_description
    type: string
    description: The textual description corresponding to the ECOG score.
---

# Eastern Cooperative Oncology Group (ECOG) Performance Status

## Description
The ECOG Performance Status scale is a widely used clinical tool that rates a patient's functional impairment on a scale from 0 (fully active) to 5 (dead). It is commonly used in oncology to assess a patient's ability to tolerate treatment, determine prognosis, and evaluate clinical trial eligibility.

## Clinical Use Case
- Determining suitability for chemotherapy or other cancer treatments
- Assessing functional status before clinical trial enrollment
- Evaluating prognosis in patients with cancer
- Guiding treatment intensity decisions and toxicity risk assessment

## ECOG Scale

| Grade | Description |
|-------|-------------|
| 0 | Fully active, able to carry on all pre-disease performance without restriction |
| 1 | Restricted in physically strenuous activity but ambulatory and able to carry out work of a light or sedentary nature (e.g., light housework, office work) |
| 2 | Ambulatory and capable of all self-care but unable to carry out any work activities; up and about more than 50% of waking hours |
| 3 | Capable of only limited self-care; confined to bed or chair more than 50% of waking hours |
| 4 | Completely disabled; cannot carry on any self-care; totally confined to bed or chair |
| 5 | Dead |

## Calculation Steps
1. Retrieve clinical data from multiple EHR tables (in order of priority):
   - **admission_record**: chief complaints, present illness, physical examination, admission diagnosis
   - **visit_inpatient**: major diagnosis, admission way, admission department (fallback)
   - **examination_report**: medical history, exam findings, exam conclusions (fallback)
   - **diagnostic_record**: diagnosis names (fallback)
2. Parse clinical indicators from the combined clinical text that map to ECOG criteria:
   - **ECOG 0**: Fully active, no restrictions, normal activity level
   - **ECOG 1**: Restricted in strenuous activity, but can do light/sedentary work; ambulatory
   - **ECOG 2**: Ambulatory, capable of all self-care, unable to work, up >50% of waking hours; symptomatic but still ambulatory
   - **ECOG 3**: Limited self-care, confined to bed/chair >50% of waking hours; includes keywords for functional decline, considerable assistance, spending more than half the day in bed, severely limited mobility/ambulation
   - **ECOG 4**: Completely disabled, no self-care, totally bed/chair bound
   - **ECOG 5**: Dead
3. Apply negation-aware keyword-based scoring rules to determine the most appropriate ECOG grade:
   - Negated phrases (e.g., "without functional limitation", "no functional limitation") are stripped before keyword matching to avoid false positives
   - Social activity reduction (e.g., "decreased social activity", "cut back on social activities") alone is NOT sufficient to override ECOG 2 indicators; it must be accompanied by strong ECOG 1 indicators (explicit evidence the patient can still perform light/sedentary work) to downgrade from ECOG 2 to ECOG 1
4. When explicit functional status keywords are absent, apply context-based assessment:
   - Advanced/metastatic cancer (Stage IV/extensive disease) suggests significant disease burden
   - Comorbidities contribute to functional limitation (with negation-aware detection to avoid false positives)
   - Outpatient presentation suggests ambulatory baseline
   - Acute systemic illness (e.g., febrile neutropenia) noted but ECOG should reflect baseline before acute event
5. Return the score, description, and reasoning trail.

## Interpretation
- **ECOG 0-1**: Generally considered good performance status; patient can usually tolerate full-dose chemotherapy
- **ECOG 2**: Intermediate performance status; treatment may be possible but with increased toxicity risk; dose modifications may be considered
- **ECOG 3-4**: Poor performance status; treatment is often palliative or supportive; aggressive chemotherapy typically contraindicated

## References
- Oken MM, Creech RH, Tormey DC, et al. Toxicity and response criteria of the Eastern Cooperative Oncology Group. Am J Clin Oncol. 1982;5(6):649-655.
- ECOG-ACRIN Cancer Research Group. ECOG Performance Status. https://ecog-acrin.org/resources/ecog-performance-status

## How to Run

python "Eastern Cooperative Oncology Group (ECOG) Performance Status/scripts/main.py" --patient_id <PATIENT_ID>
