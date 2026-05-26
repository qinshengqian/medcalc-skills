---
name: Hypopharyngeal Cancer (Pathological)
description: Pathological staging for hypopharyngeal squamous cell carcinoma using AJCC 8th edition criteria, integrating pathological T category, pathological N category (including ENE status), and M category to determine stage group.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier for EHR data retrieval
outputs:
  - name: pT_category
    type: string
    description: Pathological T category (pTis, pT1, pT2, pT3, pT4a, pT4b)
  - name: pN_category
    type: string
    description: Pathological N category (pN0, pN1, pN2a, pN2b, pN2c, pN3a, pN3b)
  - name: pM_category
    type: string
    description: Pathological M category (cM0, cM1)
  - name: stage_group
    type: string
    description: Overall pathological stage group (0, I, II, III, IVA, IVB, IVC)
---

# Hypopharyngeal Cancer (Pathological)

## Description
This calculator determines the pathological stage group for hypopharyngeal squamous cell carcinoma based on the AJCC 8th edition staging system. It integrates pathological T category, pathological N category (including extranodal extension status), and M category.

## Clinical Use Case
Used after surgical resection and neck dissection to assign final pathological staging for hypopharyngeal cancer. This guides decisions regarding adjuvant therapy (radiation with or without chemotherapy) and provides prognostic information.

## Calculation Steps

### Step 1: Determine Pathological T Category
- **pTis**: Carcinoma in situ
- **pT1**: Tumor limited to one subsite of hypopharynx and/or ≤2 cm in greatest dimension
- **pT2**: Tumor invades more than one subsite of hypopharynx or an adjacent site, or measures >2 cm but ≤4 cm in greatest dimension, without fixation of hemilarynx
- **pT3**: Tumor >4 cm in greatest dimension, or with fixation of hemilarynx, or extension to esophagus
- **pT4a**: Moderately advanced local disease - tumor invades thyroid/cricoid cartilage, hyoid bone, thyroid gland, or central compartment soft tissue
- **pT4b**: Very advanced local disease - tumor invades prevertebral fascia, encases carotid artery, or involves mediastinal structures

### Step 2: Determine Pathological N Category
- **pN0**: No regional lymph node metastasis
- **pN1**: Metastasis in a single ipsilateral lymph node ≤3 cm in greatest dimension, ENE(-)
- **pN2a**: Metastasis in a single ipsilateral lymph node >3 cm but ≤6 cm, ENE(-)
- **pN2b**: Metastasis in multiple ipsilateral lymph nodes, none >6 cm, ENE(-)
- **pN2c**: Metastasis in bilateral or contralateral lymph nodes, none >6 cm, ENE(-)
- **pN3a**: Metastasis in a lymph node >6 cm, ENE(-)
- **pN3b**: Metastasis in any lymph node(s) with ENE(+)

### Step 3: Determine M Category
- **pM0**: No distant metastasis
- **pM1**: Distant metastasis present

### Step 4: Determine Stage Group
| Stage | T | N | M |
|-------|---|---|---|
| 0 | Tis | N0 | M0 |
| I | T1 | N0 | M0 |
| II | T2 | N0 | M0 |
| III | T3 | N0 | M0 |
| III | T1-T3 | N1 | M0 |
| IVA | T4a | N0-N1 | M0 |
| IVA | T1-T4a | N2 | M0 |
| IVB | T4b | Any N | M0 |
| IVB | Any T | N3 | M0 |
| IVC | Any T | Any N | M1 |

## Interpretation
- **Stage 0**: Carcinoma in situ; no invasive disease, local excision typically curative
- **Stage I-II**: Early-stage disease; typically managed with single-modality treatment (surgery or radiation)
- **Stage III**: Locally advanced disease; often requires multimodality treatment (surgery + adjuvant radiation ± chemotherapy)
- **Stage IVA**: Moderately advanced; surgery followed by adjuvant chemoradiation typically indicated
- **Stage IVB**: Very advanced; often non-surgical management with definitive chemoradiation
- **Stage IVC**: Metastatic disease; systemic therapy-based approach

## References
- AJCC Cancer Staging Manual, 8th Edition (2017), Chapter 7: Hypopharynx
- Amin MB, Edge SB, et al., eds. AJCC Cancer Staging Manual. 8th ed. New York: Springer; 2017

## How to Run
bash
python "Hypopharyngeal Cancer (Pathological)/scripts/main.py" --patient_id <PATIENT_ID>


Example:
bash
python "Hypopharyngeal Cancer (Pathological)/scripts/main.py" --patient_id P000705_8e01278c

