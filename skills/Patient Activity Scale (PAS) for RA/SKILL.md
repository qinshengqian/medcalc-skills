---
name: Patient Activity Scale (PAS) for RA
description: Quantifies severity of rheumatoid arthritis (RA) using patient-reported symptoms including HAQ Disability Index, pain VAS, and patient global assessment VAS.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR database
outputs:
  - name: pas_score
    type: float
    description: The PAS score on a 0-10 scale
  - name: disease_activity
    type: string
    description: Disease activity category (Remission, Low/Minimal, Moderate, High/Severe)
---

# Patient Activity Scale (PAS) for RA

## Description
The Patient Activity Scale (PAS) is a patient-reported composite disease activity measure for rheumatoid arthritis. It combines three patient-reported components into a single continuous score on a 0–10 scale:
1. Health Assessment Questionnaire (HAQ) Disability Index (0–3)
2. Pain Visual Analog Scale (0–10)
3. Patient Global Assessment of Disease Activity VAS (0–10)

## Clinical Use Case
The PAS is used to quantify RA disease activity in clinical practice, observational studies, and clinical trials. It is entirely patient-reported and does not require provider joint counts or laboratory data, making it practical for routine care and waiting-room administration.

## Calculation Steps

### Step 1: Calculate the HAQ Disability Index
The HAQ Disability Index assesses 8 categories of function:
1. Dressing and Grooming
2. Arising
3. Eating
4. Walking
5. Hygiene
6. Reaching
7. Gripping
8. Other Activities

Each category has 2–3 questions scored as:
- 0 = Without any difficulty
- 1 = With some difficulty
- 2 = With much difficulty
- 3 = Unable to do

For each category, take the highest score among the questions in that category. Then adjust for aids/devices and help from another person:
- If the patient uses any aids/devices for a category, the category score is adjusted to a minimum of 2
- If the patient needs help from another person for a category, the category score is also adjusted to a minimum of 2

The HAQ-DI = sum of the 8 category scores / 8 (range 0–3)

### Step 2: Obtain Pain VAS and Patient Global Assessment VAS
- Pain VAS: Patient rates pain on a 0–10 scale (0 = no pain, 10 = worst pain imaginable)
- PtGA VAS: Patient rates overall disease impact on a 0–10 scale (0 = doing very well, 10 = doing very poorly)

### Step 3: Calculate PAS
**Formula:** PAS = (HAQ × 3.33 + Pain VAS + PtGA VAS) / 3

## Interpretation

| Category | PAS Score Range |
|---|---|
| Remission | 0.00–0.25 |
| Low/Minimal Disease Activity | 0.26–3.70 |
| Moderate Disease Activity | 3.71 to <8.0 |
| High/Severe Disease Activity | 8.00–10.00 |

## References
1. Wolfe F, Michaud K, Pincus T. A composite disease activity scale for clinical practice, observational studies, and clinical trials: the Patient Activity Scale (PAS/PAS-II). J Rheumatol. 2005;32:2410–2415.
2. Anderson JK, Zimmerman L, Caplan L, et al. Measures of rheumatoid arthritis disease activity: Patient (PtGA) and provider (PrGA) global assessment of disease activity. Arthritis Care Res (Hoboken). 2011;63(Suppl):S14–36.
3. Anderson J, Caplan L, Yazdany J, et al. Rheumatoid arthritis disease activity measures: American College of Rheumatology recommendations for use in clinical practice. Arthritis Care Res (Hoboken). 2012;64(5):640–647.

## How to Run
Execute the following command to calculate the PAS score for a specific patient:

bash
python "Patient Activity Scale (PAS) for RA/scripts/main.py" --patient_id <PATIENT_ID>


The script will:
1. Query the EHR database for the patient's functional status and patient-reported outcomes from the admission record
2. Parse the clinical narrative to derive HAQ category scores, pain VAS, and patient global VAS
3. Calculate the HAQ Disability Index
4. Compute the PAS score and determine the disease activity category
5. Output the results as JSON