---
name: Karnofsky Performance Status Scale
description: Assesses a patient's functional status and ability to perform activities of daily living using the Karnofsky Performance Status (KPS) scale (0-100).
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier
  - name: clinical_text
    type: string
    description: Clinical notes containing functional status, ambulation ability, self-care capability, and symptom burden
outputs:
  - name: kps_score
    type: integer
    description: Karnofsky Performance Status score (0-100, in increments of 10)
  - name: kps_description
    type: string
    description: Description corresponding to the KPS score
---

# Karnofsky Performance Status (KPS) Scale

## Description
The Karnofsky Performance Status scale is a standardized method used to assess a patient's overall functional status and ability to carry out activities of daily living. It is widely used in oncology to determine appropriate treatment, assess prognosis, and evaluate clinical trial eligibility. Scores range from 0 (dead) to 100 (normal function), in increments of 10.

## Clinical Use Case
Used at diagnosis and throughout treatment to:
- Determine fitness for chemotherapy, surgery, or other treatments
- Assess prognosis (lower scores correlate with worse outcomes)
- Guide dose modifications and supportive care decisions
- Evaluate clinical trial eligibility (many trials require KPS ≥ 60 or ≥ 70)
- Help decide between curative vs. palliative treatment approaches

## KPS Scale

| Score | Description |
|-------|-------------|
| 100 | Normal; no complaints; no evidence of disease |
| 90 | Able to carry on normal activity; minor signs or symptoms of disease |
| 80 | Normal activity with effort; some signs or symptoms of disease |
| 70 | Cares for self; unable to carry on normal activity or to do active work |
| 60 | Requires occasional assistance, but is able to care for most personal needs |
| 50 | Requires considerable assistance and frequent medical care |
| 40 | Disabled; requires special care and assistance |
| 30 | Severely disabled; hospitalization indicated though death not imminent |
| 20 | Very sick; hospitalization necessary; active supportive treatment necessary |
| 10 | Moribund; fatal processes progressing rapidly |
| 0 | Dead |

## Calculation Steps
1. Retrieve the patient's admission record and clinical notes from the EHR
2. Extract key functional status indicators:
   - Ability to perform activities of daily living (ADLs): feeding, bathing, grooming, dressing, toileting
   - Ambulation status: independent, with assistive device, or bed-bound
   - Self-care capability: fully independent, occasional assistance needed, considerable assistance needed
   - Work/activity capacity: normal activity, restricted activity, unable to work
   - Proportion of time spent in bed/resting vs. up and about
   - Need for medical care or hospitalization
3. Map clinical findings to the KPS scale based on the most restrictive criterion
4. Assign the appropriate KPS score

## Key Decision Criteria
- **KPS 100**: Normal function, no complaints, no evidence of disease
- **KPS 90**: Normal activity with minor signs/symptoms
- **KPS 80**: Normal activity with effort; some signs/symptoms of disease
- **KPS 70**: Cares for self; unable to carry on normal activity or do active work (fully independent in ADLs but restricted in broader activities)
- **KPS 60**: Requires occasional assistance but able to care for most personal needs (needs help with some ADLs but manages most independently)
- **KPS 50**: Requires considerable assistance and frequent medical care
- **KPS 40**: Disabled; requires special care and assistance
- **KPS 30**: Severely disabled; hospitalization indicated
- **KPS 20**: Very sick; hospitalization with active supportive treatment
- **KPS 10**: Moribund; fatal processes progressing rapidly
- **KPS 0**: Dead

## Interpretation
- **KPS 80-100**: Good performance status; able to carry on normal activity; typically eligible for standard treatment regimens
- **KPS 60-70**: Intermediate performance status; may still receive treatment but with closer monitoring; borderline for some clinical trials
- **KPS 40-50**: Poor performance status; often treated with palliative intent or dose-reduced regimens; requires considerable assistance
- **KPS 0-30**: Very poor performance status; supportive/palliative care focus

## References
1. Karnofsky DA, Abelmann WH, Craver LF, Burchenal JH. The use of the nitrogen mustards in the palliative treatment of carcinoma. Cancer. 1948;1(4):634-656.
2. Mor V, Laliberte L, Morris JN, Wiemann M. The Karnofsky Performance Status Scale: An examination of its reliability and validity in a research setting. Cancer. 1984;53(9):2002-2007.
3. NCCN Clinical Practice Guidelines in Oncology.

## How to Run
bash
python Karnofsky\ Performance\ Status\ Scale/scripts/main.py --patient_id <PATIENT_ID>
