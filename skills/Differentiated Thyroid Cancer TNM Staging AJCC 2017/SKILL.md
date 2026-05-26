---
name: Differentiated Thyroid Cancer TNM Staging
description: TNM staging for differentiated thyroid cancer (papillary and follicular) using AJCC 8th edition (2017) criteria, incorporating age-dependent staging rules.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier used to retrieve clinical data from the EHR database
outputs:
  - name: t_category
    type: string
    description: Primary tumor category (T1, T1a, T1b, T2, T3, T3a, T3b, T4a, T4b)
  - name: n_category
    type: string
    description: Regional lymph node category (N0, N1a, N1b)
  - name: m_category
    type: string
    description: Distant metastasis category (M0, M1)
  - name: stage_group
    type: string
    description: Overall AJCC prognostic stage group (I, II, III, IVA, IVB)
---

# Differentiated Thyroid Cancer TNM Staging

## Description
This calculator determines the TNM stage for differentiated thyroid cancers (papillary and follicular thyroid carcinoma) using the AJCC 8th edition (2017) staging system. The staging is age-dependent, with significantly different stage groupings for patients younger than 55 years versus those 55 years and older.

## Clinical Use Case
Used to stage patients with confirmed papillary or follicular thyroid carcinoma based on pathology and imaging findings. This staging is critical for prognosis determination, treatment planning, and multidisciplinary coordination—especially in patients with synchronous malignancies.

## Calculation Steps

### Step 1: Determine T Category
- **T1**: Tumor ≤2 cm, limited to the thyroid
  - T1a: Tumor ≤1 cm
  - T1b: Tumor >1 cm but ≤2 cm
- **T2**: Tumor >2 cm but ≤4 cm, limited to the thyroid
- **T3**: Tumor >4 cm limited to the thyroid (T3a), OR any tumor with minimal extrathyroidal extension (T3b)
- **T4a**: Tumor with gross extrathyroidal extension invading subclavicular muscles, larynx, trachea, esophagus, or recurrent laryngeal nerve
- **T4b**: Tumor with gross extrathyroidal extension invading prevertebral fascia or encasing carotid artery or mediastinal vessels

### Step 2: Determine N Category
- **N0**: No regional lymph node metastasis
- **N1a**: Metastasis to level VI (pretracheal, paratracheal, prelaryngeal/Delphian) or superior mediastinal lymph nodes
- **N1b**: Metastasis to unilateral, bilateral, or contralateral cervical (levels I–V) or retropharyngeal lymph nodes

### Step 3: Determine M Category
- **M0**: No distant metastasis
- **M1**: Distant metastasis present

### Step 4: Determine Stage Group
**Age <55 years:**
- Stage I: Any T, Any N, M0
- Stage II: Any T, Any N, M1

**Age ≥55 years:**
- Stage I: T1–T2, N0, M0
- Stage II: T1–T2, N1, M0 OR T3, N0–N1, M0
- Stage III: T4a, N0–N1, M0
- Stage IVA: T4b, Any N, M0
- Stage IVB: Any T, Any N, M1

## Interpretation
For patients ≥55 years with differentiated thyroid cancer, the presence of any nodal metastasis (N1) upstages to at least Stage II, while distant metastasis (M1) indicates Stage IVB disease. For patients <55 years, the only discriminator between Stage I and II is the presence of distant metastasis; all localized and regionally advanced disease is Stage I.

## References
- American Joint Committee on Cancer (AJCC). AJCC Cancer Staging Manual. 8th edition. New York: Springer; 2017.
- Tuttle RM, et al. Updated American Joint Committee on Cancer/Tumor-Node-Metastasis Staging System for Differentiated and Anaplastic Thyroid Cancer. Thyroid. 2017;27(6):751-756.

## How to Run
bash
python Differentiated Thyroid Cancer TNM Staging AJCC 2017/scripts/main.py --patient_id <PATIENT_ID>
