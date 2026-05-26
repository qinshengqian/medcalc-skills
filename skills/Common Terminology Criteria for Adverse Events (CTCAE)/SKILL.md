---
name: Common Terminology Criteria for Adverse Events (CTCAE) Hematologic Toxicity Grading
description: Grades the severity of hematologic toxicities (neutropenia, febrile neutropenia, anemia, thrombocytopenia) using the NCI CTCAE v5 criteria.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: neutropenia_grade
    type: integer
    description: CTCAE toxicity grade (0-4) for neutropenia
  - name: febrile_neutropenia_grade
    type: integer
    description: CTCAE toxicity grade (0-4) for febrile neutropenia; requires ANC < 1.0 x10^9/L AND fever >= 38.3 C (or >= 38.0 C sustained)
  - name: anemia_grade
    type: integer
    description: CTCAE toxicity grade (0-4) for anemia
  - name: thrombocytopenia_grade
    type: integer
    description: CTCAE toxicity grade (0-4) for thrombocytopenia
  - name: lymphopenia_grade
    type: integer
    description: CTCAE toxicity grade (0-4) for lymphopenia
---

# Common Terminology Criteria for Adverse Events (CTCAE) Hematologic Toxicity Grading

## Description
This calculator determines the CTCAE toxicity grades for key hematologic adverse events — neutropenia, febrile neutropenia, anemia, and thrombocytopenia — based on laboratory values and vital signs. The CTCAE grading system is the standard classification used in oncology clinical trials and clinical practice to document and grade the severity of adverse events from cancer treatment.

## Clinical Use Case
Used when a patient on chemotherapy, immunotherapy, or other myelosuppressive therapy presents with cytopenias and/or fever, and the clinician needs to:
- Document the severity of hematologic toxicities for adverse event reporting
- Determine if febrile neutropenia criteria are met (critical for treatment pathway decisions)
- Guide clinical decision-making regarding dose modifications, growth factor support, transfusion, infection precautions, and inpatient vs. outpatient management
- Assess the need for escalated monitoring or prophylaxis before initiating further immunosuppression

## Calculation Steps

### Neutropenia (based on ANC in x10^9/L)
1. Retrieve ANC from laboratory_result table (test_item_name = 'Absolute Neutrophil Count')
2. Apply CTCAE v5 neutropenia grading:
   - Grade 0 (Normal): ANC >= 2.0 x10^9/L
   - Grade 1 (Mild): ANC 1.5-1.9 x10^9/L
   - Grade 2 (Moderate): ANC 1.0-1.4 x10^9/L
   - Grade 3 (Severe): ANC 0.5-0.9 x10^9/L
   - Grade 4 (Life-threatening): ANC < 0.5 x10^9/L

### Febrile Neutropenia (based on ANC and temperature)
1. Retrieve ANC from laboratory_result and temperature from vital_signs
2. Febrile neutropenia requires BOTH:
   - ANC < 1.0 x10^9/L (Grade 3 or 4 neutropenia threshold)
   - Fever: single oral temperature >= 38.3 C OR temperature >= 38.0 C sustained over 1 hour
3. Apply CTCAE v5 febrile neutropenia grading:
   - Grade 3: ANC < 1.0 x10^9/L with fever; hospitalization indicated
   - Grade 4: Life-threatening consequences; urgent intervention indicated
   - Grade 5: Death

**Important distinction**: Febrile neutropenia is a separate CTCAE term from neutropenia. A patient may have Grade 4 neutropenia (ANC < 0.5) but Grade 3 febrile neutropenia, since the febrile neutropenia grading starts at Grade 3 when criteria are met.

### Anemia (based on Hemoglobin in g/dL)
1. Retrieve Hemoglobin from laboratory_result table (test_item_name = 'Hemoglobin')
2. Apply CTCAE v5 anemia grading:
   - Grade 0 (Normal): Hgb >= LLN (10.0 g/dL for adult males)
   - Grade 1 (Mild): Hgb < LLN - 10.0 g/dL
   - Grade 2 (Moderate): Hgb < 10.0 - 8.0 g/dL
   - Grade 3 (Severe): Hgb < 8.0 g/dL; transfusion indicated
   - Grade 4 (Life-threatening): Life-threatening consequences; urgent intervention indicated

### Thrombocytopenia (based on Platelet Count in x10^9/L)
1. Retrieve Platelet Count from laboratory_result table (test_item_name = 'Platelet Count')
2. Apply CTCAE v5 thrombocytopenia grading:
   - Grade 0 (Normal): Platelets >= LLN (150 x10^9/L)
   - Grade 1 (Mild): Platelets < LLN - 75 x10^9/L
   - Grade 2 (Moderate): Platelets < 75 - 50 x10^9/L
   - Grade 3 (Severe): Platelets < 50 - 25 x10^9/L
   - Grade 4 (Life-threatening): Platelets < 25 x10^9/L

### Lymphopenia (based on Absolute Lymphocyte Count in x10^9/L)
1. Retrieve Absolute Lymphocyte Count from laboratory_result table (test_item_name = 'Absolute Lymphocyte Count')
2. Obtain LLN from normal_low field (default 1.0 x10^9/L if unavailable)
3. Apply CTCAE v5 lymphopenia grading:
   - Grade 0 (Normal): ALC >= LLN
   - Grade 1 (Mild): ALC < LLN – 0.8 x10^9/L
   - Grade 2 (Moderate): ALC < 0.8 – 0.5 x10^9/L
   - Grade 3 (Severe): ALC < 0.5 – 0.2 x10^9/L
   - Grade 4 (Life-threatening): ALC < 0.2 x10^9/L

## Interpretation
- **Grade 1**: Mild; generally does not require intervention; monitor
- **Grade 2**: Moderate; may require dose adjustment, growth factor consideration, or closer monitoring
- **Grade 3**: Severe; requires close monitoring, growth factor support, transfusion consideration, and infection precautions; for febrile neutropenia, hospitalization is indicated
- **Grade 4**: Life-threatening; immediate intervention required; strict infection precautions; inpatient management with ICU consideration

### Key Clinical Insight for Febrile Neutropenia
When a patient has Grade 4 neutropenia (ANC < 0.5 x10^9/L) WITH fever, the febrile neutropenia is graded as Grade 3 per CTCAE. However, the combination of Grade 4 neutropenia depth and fever represents an extremely high-risk scenario that warrants inpatient management regardless of hemodynamic stability, as the risk of rapid clinical deterioration is extremely high with such profound immune compromise.

## References
- National Cancer Institute. Common Terminology Criteria for Adverse Events (CTCAE) Version 5.0. U.S. Department of Health and Human Services. November 27, 2017.
- Available at: https://ctep.cancer.gov/protocolDevelopment/electronic_applications/docs/CTCAE_v5_Quick_Reference_8.5x11.pdf

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>
