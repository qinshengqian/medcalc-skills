---
name: Lung Cancer TNM Staging
description: Classifies lung cancer anatomically using the AJCC 8th edition (2017) TNM staging system based on primary tumor size and extent (T), regional lymph node involvement (N), and distant metastasis (M).
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to query EHR data for diagnosis, pathology, and imaging findings.
outputs:
  - name: T_stage
    type: string
    description: Primary tumor classification (e.g., Tis, T1a, T1b, T1c, T2a, T2b, T3, T4)
  - name: N_stage
    type: string
    description: Regional lymph node classification (N0, N1, N2, N3)
  - name: M_stage
    type: string
    description: Distant metastasis classification (M0, M1a, M1b, M1c)
  - name: AJCC_stage_group
    type: string
    description: AJCC prognostic stage group (e.g., IA1, IA2, IA3, IB, IIA, IIB, IIIA, IIIB, IIIC, IVA, IVB)
---

# Lung Cancer TNM Staging

## Description
The TNM staging system anatomically classifies lung malignancies based on the size and extent of the primary tumor, regional lymph node involvement, and distant metastases. This calculator uses the AJCC Cancer Staging Manual, 8th edition (2017), which applies to non-small cell lung cancer (NSCLC) and is also used for small cell lung cancer staging.

## Clinical Use Case
This calculator is used when a patient has a confirmed or suspected diagnosis of lung cancer and the clinician needs to determine the anatomic extent of disease to guide treatment planning, including surgical resectability, radiation field design, systemic therapy selection, and eligibility for clinical trials.

## Calculation Steps

### Step 1: Determine T Stage (Primary Tumor)
- **TX**: Primary tumor cannot be assessed, or tumor proven by presence of malignant cells in sputum or bronchial washings but not visualized by imaging or bronchoscopy
- **T0**: No evidence of primary tumor
- **Tis**: Carcinoma in situ (adenocarcinoma in situ or squamous cell carcinoma in situ)
- **T1**: Tumor ≤3 cm in greatest dimension, surrounded by lung or visceral pleura, without bronchoscopic evidence of invasion more proximal than the lobar bronchus
  - **T1a**: Tumor ≤1 cm in greatest dimension
  - **T1b**: Tumor >1 cm but ≤2 cm in greatest dimension
  - **T1c**: Tumor >2 cm but ≤3 cm in greatest dimension
- **T2**: Tumor >3 cm but ≤5 cm OR tumor with any of the following features: involves main bronchus regardless of distance from carina but without carinal involvement, invades visceral pleura, associated with atelectasis or obstructive pneumonitis extending to the hilum
  - **T2a**: Tumor >3 cm but ≤4 cm in greatest dimension
  - **T2b**: Tumor >4 cm but ≤5 cm in greatest dimension
- **T3**: Tumor >5 cm but ≤7 cm OR tumor with any of: invasion of chest wall (including parietal pleura), phrenic nerve, parietal pericardium; or separate tumor nodule(s) in the same lobe
- **T4**: Tumor >7 cm OR tumor with any of: invasion of diaphragm, mediastinum, heart, great vessels, trachea, recurrent laryngeal nerve, esophagus, vertebral body, carina; separate tumor nodule(s) in a different ipsilateral lobe

### Step 2: Determine N Stage (Regional Lymph Nodes)
- **NX**: Regional lymph nodes cannot be assessed
- **N0**: No regional lymph node metastasis
- **N1**: Metastasis in ipsilateral peribronchial and/or ipsilateral hilar lymph nodes and intrapulmonary nodes, including involvement by direct extension
- **N2**: Metastasis in ipsilateral mediastinal and/or subcarinal lymph nodes
- **N3**: Metastasis in contralateral mediastinal, contralateral hilar, ipsilateral or contralateral scalene, or supraclavicular lymph nodes

### Step 3: Determine M Stage (Distant Metastasis)
- **M0**: No distant metastasis
- **M1a**: Separate tumor nodule(s) in a contralateral lobe; tumor with pleural or pericardial nodules; malignant pleural or pericardial effusion
- **M1b**: Single extrathoracic metastasis in a single organ
- **M1c**: Multiple extrathoracic metastases in one or more organs

### Step 4: Assign Stage Group (AJCC 8th Edition)
| Stage | T | N | M |
|-------|---|---|---|
| Occult carcinoma | TX | N0 | M0 |
| 0 | Tis | N0 | M0 |
| IA1 | T1a | N0 | M0 |
| IA2 | T1b | N0 | M0 |
| IA3 | T1c | N0 | M0 |
| IB | T2a | N0 | M0 |
| IIA | T2b | N0 | M0 |
| IIB | T1a-T2b | N1 | M0 |
| IIB | T3 | N0 | M0 |
| IIIA | T1a-T2b | N2 | M0 |
| IIIA | T3 | N1 | M0 |
| IIIA | T4 | N0-N1 | M0 |
| IIIB | T1a-T2b | N3 | M0 |
| IIIB | T3-T4 | N2 | M0 |
| IIIC | T3-T4 | N3 | M0 |
| IVA | Any T | Any N | M1a |
| IVA | Any T | Any N | M1b |
| IVB | Any T | Any N | M1c |

## Interpretation
- **Stage 0 (Tis N0 M0)**: Carcinoma in situ; typically managed with surgical resection (limited resection) or endobronchial therapy.
- **Stage IA (T1 N0 M0)**: Small tumors ≤3 cm without nodal or distant spread; surgical resection is standard, with sub-lobar resection considered for very small tumors.
- **Stage IB–IIA**: Early-stage disease; surgery is primary treatment, with adjuvant chemotherapy considered for select patients.
- **Stage IIB–IIIA**: Locoregionally advanced disease; multimodality therapy (surgery + chemotherapy ± radiation) is standard.
- **Stage IIIB–IIIC**: Locally advanced, typically unresectable; definitive chemoradiation is standard, with immunotherapy consolidation.
- **Stage IV**: Metastatic disease; systemic therapy (targeted therapy, immunotherapy, chemotherapy) with palliative intent.

## References
- American Joint Committee on Cancer (AJCC). AJCC Cancer Staging Manual. 8th edition. New York: Springer; 2017.
- Goldstraw P, et al. The IASLC Lung Cancer Staging Project: Proposals for Revision of the TNM Stage Groupings in the Forthcoming (Eighth) Edition of the TNM Classification for Lung Cancer. J Thorac Oncol. 2016;11(1):39-51.

## How to Run
bash
python "Lung Cancer TNM Staging/scripts/main.py" --patient_id <PATIENT_ID>
