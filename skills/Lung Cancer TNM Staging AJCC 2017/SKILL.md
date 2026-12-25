---
name: Lung Cancer TNM Staging | AJCC 2017
description: AJCC 8th Edition (2017) TNM staging for lung cancer based on tumor size and invasion (T), regional lymph node involvement (N), distant metastasis (M), and anatomic stage/prognostic groups
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR database
outputs:
  - name: T_category
    type: string
    description: T category (T1a, T1b, T1c, T2a, T2b, T3, T4)
  - name: N_category
    type: string
    description: N category (N0, N1, N2, N3)
  - name: M_category
    type: string
    description: Distant metastasis category (M0, M1a, M1b, M1c)
  - name: stage_group
    type: string
    description: AJCC prognostic stage group (IA1, IA2, IA3, IB, IIA, IIB, IIIA, IIIB, IIIC, IVA, IVB)
  - name: tumor_size_cm
    type: float
    description: Tumor size in centimeters
---

# Lung Cancer: TNM Staging | AJCC 2017

## Description
This calculator determines the AJCC 8th Edition (2017) TNM stage for lung cancer based on tumor size and local invasion (T), regional lymph node involvement (N), and distant metastasis (M). It supports both clinical (cTNM) and pathologic (pTNM) staging.

## Clinical Use Case
Used for initial staging of non-small cell lung cancer (NSCLC) after diagnostic workup including CT, PET-CT, and tissue sampling (biopsy, EBUS-TBNA, mediastinoscopy). Essential for treatment planning (surgery vs. chemoradiation) and prognosis estimation.

## Calculation Steps

### T Category (Primary Tumor)
- **T1**: Tumor ≤3 cm, surrounded by lung or visceral pleura, not involving main bronchus
  - **T1a**: Tumor ≤1 cm
  - **T1b**: Tumor >1 cm but ≤2 cm
  - **T1c**: Tumor >2 cm but ≤3 cm
- **T2**: Tumor >3 cm but ≤5 cm OR tumor with any of: involves main bronchus (≥2 cm from carina), invades visceral pleura, associated atelectasis/pneumonitis extending to hilum
  - **T2a**: Tumor >3 cm but ≤4 cm
  - **T2b**: Tumor >4 cm but ≤5 cm
- **T3**: Tumor >5 cm but ≤7 cm OR invading chest wall, phrenic nerve, parietal pleura, OR separate tumor nodule(s) in same lobe
- **T4**: Tumor >7 cm OR invading diaphragm, mediastinum, heart, great vessels, trachea, esophagus, vertebral body, carina, OR separate tumor nodule(s) in different ipsilateral lobe

### N Category (Regional Lymph Nodes)
- **N0**: No regional lymph node metastasis
- **N1**: Metastasis to ipsilateral peribronchial and/or ipsilateral hilar lymph nodes and intrapulmonary nodes
- **N2**: Metastasis to ipsilateral mediastinal and/or subcarinal lymph nodes
- **N3**: Metastasis to contralateral mediastinal, contralateral hilar, ipsilateral/contralateral scalene, or supraclavicular lymph nodes

### M Category (Distant Metastasis)
- **M0**: No distant metastasis
- **M1a**: Separate tumor nodule(s) in contralateral lung; pleural nodules; malignant pleural or pericardial effusion
- **M1b**: Single extrathoracic metastasis in a single organ
- **M1c**: Multiple extrathoracic metastases in one or more organs

### AJCC 8th Edition Stage Groups
| Stage | T | N | M |
|-------|---|---|---|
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
| IIIB | T3 | N2 | M0 |
| IIIB | T4 | N2 | M0 |
| IIIC | T3 | N3 | M0 |
| IIIC | T4 | N3 | M0 |
| IVA | Any T | Any N | M1a or M1b |
| IVB | Any T | Any N | M1c |

## Interpretation
- Stage IA (IA1-IA3): Surgical resection is standard; 5-year survival 68-92%
- Stage IB: Surgery ± adjuvant chemotherapy for high-risk features
- Stage IIA-IIB: Surgery + adjuvant chemotherapy; consider neoadjuvant approach
- Stage IIIA: Multimodality therapy (surgery + chemo/RT or definitive chemoradiation)
- Stage IIIB-IIIC: Definitive chemoradiation ± immunotherapy
- Stage IV: Systemic therapy (targeted, immunotherapy, chemotherapy) based on molecular profiling

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>



## References
- AJCC Cancer Staging Manual, 8th Edition (2017)
- Amin MB, Edge SB, Greene FL, et al., eds. Springer; 2017.
- Goldstraw P, et al. IASLC Staging Project: Proposals for Revision of the TNM Stage Groupings. J Thorac Oncol. 2016;11(1):39-51.
- NCCN Clinical Practice Guidelines in Oncology: Non-Small Cell Lung Cancer