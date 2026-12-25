---
name: Differentiated Thyroid Cancer TNM Staging
description: AJCC 8th Edition TNM staging for differentiated thyroid carcinoma (papillary and follicular), incorporating age at diagnosis, tumor size, extrathyroidal extension, nodal status, and distant metastasis.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier used to query EHR data
outputs:
  - name: t_category
    type: string
    description: Clinical T category (T1a, T1b, T2, T3a, T3b, T4a, T4b)
  - name: n_category
    type: string
    description: Clinical N category (N0a, N0b, N1a, N1b)
  - name: m_category
    type: string
    description: Clinical M category (M0, M1)
  - name: stage_group
    type: string
    description: Overall stage group (I, II, III, IVA, IVB)
---

# Differentiated Thyroid Cancer TNM Staging

## Description
This calculator determines the AJCC 8th Edition TNM stage for differentiated thyroid carcinoma (papillary and follicular types). Age at diagnosis is a critical staging variable that fundamentally alters the stage group assignment.

## Clinical Use Case
Used when a patient is diagnosed with papillary or follicular thyroid carcinoma and needs formal TNM staging to guide surgical planning (extent of thyroidectomy), adjuvant therapy decisions (radioactive iodine), prognostic risk categorization, and surveillance strategy.

## Calculation Steps

### Step 1: Determine Age Category
- Age < 55 years at diagnosis
- Age ≥ 55 years at diagnosis

### Step 2: Determine T Category (Primary Tumor)
- **T1a**: Tumor ≤1 cm, limited to thyroid
- **T1b**: Tumor >1 cm but ≤2 cm, limited to thyroid
- **T2**: Tumor >2 cm but ≤4 cm, limited to thyroid
- **T3a**: Tumor >4 cm, limited to thyroid
- **T3b**: Tumor of any size with minimal extrathyroidal extension to strap muscles (sternohyoid, sternothyroid, thyrohyoid, or omohyoid)
- **T4a**: Gross extrathyroidal extension invading subclavian vessels, trachea, esophagus, or recurrent laryngeal nerve
- **T4b**: Prevertebral fascia or encasing carotid artery or mediastinal vessels

### Step 3: Determine N Category (Regional Lymph Nodes)
- **N0a**: One or more cytologically/histologically confirmed benign lymph nodes
- **N0b**: No radiological or clinical evidence of locoregional lymph node metastasis
- **N1a**: Metastasis to level VI (pretracheal, paratracheal, prelaryngeal/Delphian) or superior mediastinal lymph nodes
- **N1b**: Metastasis to unilateral, bilateral, or contralateral cervical (levels I–V) or retropharyngeal lymph nodes

### Step 4: Determine M Category (Distant Metastasis)
- **M0**: No distant metastasis
- **M1**: Distant metastasis (typically lung, bone, brain)

### Step 5: Assign Stage Group

**Age < 55 years:**
| Stage | T | N | M |
|-------|-----|-----|-----|
| I | Any T | Any N | M0 |
| II | Any T | Any N | M1 |

**Age ≥ 55 years:**
| Stage | T | N | M |
|-------|-----|-----|-----|
| I | T1 | N0 | M0 |
| I | T2 | N0 | M0 |
| II | T1 | N1 | M0 |
| II | T2 | N1 | M0 |
| II | T3 | N0 | M0 |
| III | T3 | N1 | M0 |
| III | T4a | N0 | M0 |
| IVA | T4a | N1 | M0 |
| IVA | T4b | Any N | M0 |
| IVB | Any T | Any N | M1 |

## Interpretation
- **Stage I** (age ≥55): Excellent prognosis; thyroidectomy ± radioactive iodine based on risk stratification
- **Stage II**: Good prognosis; typically requires total thyroidectomy with radioactive iodine
- **Stage III**: Intermediate risk; requires total thyroidectomy, often with radioactive iodine and possibly external beam radiation
- **Stage IVA**: Higher risk; aggressive multimodality therapy warranted
- **Stage IVB**: Distant metastatic disease; systemic therapy considerations

For patients <55 years, prognosis is generally favorable even with nodal disease, as age is the dominant prognostic factor.

## References
- AJCC Cancer Staging Manual, 8th Edition (2017)
- Amin MB, Edge SB, et al., eds. Springer, New York
- ATA Guidelines for Adult Patients with Thyroid Nodules and Differentiated Thyroid Cancer (2015)

## How to Run
bash
python "Differentiated Thyroid Cancer TNM Staging/scripts/main.py" --patient_id <PATIENT_ID>
