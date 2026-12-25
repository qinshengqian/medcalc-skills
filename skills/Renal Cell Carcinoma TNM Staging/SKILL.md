---
name: Renal Cell Carcinoma TNM Staging
description: AJCC 8th Edition (2017) TNM staging for renal cell carcinoma based on primary tumor extent, regional lymph node involvement, and distant metastasis.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: t_category
    type: string
    description: Primary tumor category (T1, T1a, T1b, T2, T2a, T2b, T3, T3a, T3b, T3c, T4)
  - name: n_category
    type: string
    description: Regional lymph node category (N0, N1)
  - name: m_category
    type: string
    description: Distant metastasis category (M0, M1)
  - name: anatomic_stage
    type: string
    description: Overall AJCC anatomic stage (I, II, III, IV)
---

# Renal Cell Carcinoma TNM Staging

## Description
This calculator determines the AJCC 8th Edition (2017) TNM stage for renal cell carcinoma based on the anatomic extent of the primary tumor (T), regional lymph node involvement (N), and the presence or absence of distant metastasis (M). The staging system anatomically classifies malignancies and helps physicians decide eligibility for clinical trials, define a patient's prognosis, and determine best treatment options.

## Clinical Use Case
Used when a patient has been diagnosed with renal cell carcinoma and the clinician needs to determine the anatomic stage based on pathology and imaging findings. This is essential for treatment planning and prognostication.

## TNM Definitions (AJCC 8th Edition, 2017)

### Primary Tumor (T)
- **TX**: Primary tumor cannot be assessed
- **T0**: No evidence of primary tumor
- **T1**: Tumor ≤7 cm in greatest dimension, limited to the kidney
  - **T1a**: Tumor ≤4 cm, limited to the kidney
  - **T1b**: Tumor >4 cm but ≤7 cm, limited to the kidney
- **T2**: Tumor >7 cm in greatest dimension, limited to the kidney
  - **T2a**: Tumor >7 cm but ≤10 cm, limited to the kidney
  - **T2b**: Tumor >10 cm, limited to the kidney
- **T3**: Tumor extends into major veins or perinephric tissues but not into the ipsilateral adrenal gland and not beyond Gerota fascia
  - **T3a**: Tumor extends into the renal vein or its segmental branches, or tumor invades perirenal and/or renal sinus fat but not beyond Gerota fascia
  - **T3b**: Tumor extends into the inferior vena cava below the diaphragm
  - **T3c**: Tumor extends into the inferior vena cava above the diaphragm or invades the wall of the vena cava
- **T4**: Tumor invades beyond Gerota fascia (including contiguous extension into the ipsilateral adrenal gland)

### Regional Lymph Nodes (N)
- **NX**: Regional lymph nodes cannot be assessed
- **N0**: No regional lymph node metastasis
- **N1**: Metastasis in regional lymph node(s)

### Distant Metastasis (M)
- **M0**: No distant metastasis
- **M1**: Distant metastasis present

## Anatomic Stage/Prognostic Groups

| Stage | T | N | M |
|-------|---|---|---|
| **I** | T1 | N0 | M0 |
| **II** | T2 | N0 | M0 |
| **III** | T1 or T2 | N1 | M0 |
| **III** | T3 | N0 or N1 | M0 |
| **IV** | T4 | Any N | M0 |
| **IV** | Any T | Any N | M1 |

## Calculation Steps
1. Query the EHR database for the patient's pathology diagnosis from diagnostic_record to extract T category details (tumor size, invasion patterns)
2. Query examination_report for imaging findings indicating distant metastasis (lung nodules, bone lesions, etc.)
3. Determine T category based on tumor size and extent of invasion
4. Determine N category based on lymph node pathology or imaging
5. Determine M category based on presence of distant metastases on imaging
6. Map (T, N, M) to anatomic stage per AJCC 8th Edition grouping table

## Interpretation
- **Stage I**: Early-stage disease confined to the kidney, ≤7 cm; excellent prognosis
- **Stage II**: Larger tumor still confined to the kidney, >7 cm; good prognosis
- **Stage III**: Locally advanced disease with venous/perinephric invasion or nodal involvement; intermediate prognosis
- **Stage IV**: Advanced disease with distant metastasis or invasion beyond Gerota fascia; poor prognosis

## References
- American Joint Committee on Cancer (AJCC). AJCC Cancer Staging Manual. 8th edition. New York: Springer; 2017.

## How to Run
bash
python "Renal Cell Carcinoma TNM Staging/scripts/main.py" --patient_id <PATIENT_ID>

