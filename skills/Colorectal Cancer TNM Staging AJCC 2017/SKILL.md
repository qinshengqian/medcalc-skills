---
name: Colorectal Cancer TNM Staging | AJCC 2017
description: AJCC 8th Edition (2017) TNM staging for colorectal carcinoma based on pathologic T, N, M classification and prognostic stage groups
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR database
outputs:
  - name: T_category
    type: string
    description: Pathologic T category (pT1, pT2, pT3, pT4a, pT4b)
  - name: N_category
    type: string
    description: Pathologic N category (pN0, pN1a, pN1b, pN1c, pN2a, pN2b)
  - name: M_category
    type: string
    description: Distant metastasis category (M0, M1a, M1b)
  - name: stage_group
    type: string
    description: AJCC prognostic stage group (I, IIA, IIB, IIC, IIIA, IIIB, IIIC, IVA, IVB)
  - name: mmr_status
    type: string
    description: Mismatch repair protein status (intact/pMMR or deficient/dMMR)
  - name: cea_level
    type: float
    description: CEA level in ng/mL
---

# Colorectal Cancer: TNM Staging | AJCC 2017

## Description
This calculator determines the AJCC 8th Edition (2017) TNM pathologic stage group for colorectal adenocarcinoma based on depth of tumor invasion (T), number of positive regional lymph nodes (N), presence or absence of distant metastasis (M), and additional prognostic factors including MMR status and CEA level.

## Clinical Use Case
Used after surgical resection and pathologic evaluation of the primary colorectal tumor and regional lymph nodes to assign a pathologic TNM stage. Essential for guiding adjuvant therapy decisions and prognosis estimation.

## Calculation Steps

### T Category (Primary Tumor)
- **pT1**: Tumor invades the submucosa
- **pT2**: Tumor invades the muscularis propria
- **pT3**: Tumor extends through the muscularis propria into the pericolorectal tissues
- **pT4a**: Tumor penetrates the visceral peritoneum
- **pT4b**: Tumor directly invades or adheres to other organs/structures

### N Category (Regional Lymph Nodes)
- **pN0**: No regional lymph node metastasis
- **pN1a**: 1 positive regional lymph node
- **pN1b**: 2-3 positive regional lymph nodes
- **pN1c**: Tumor deposit(s) without positive lymph nodes
- **pN2a**: 4-6 positive regional lymph nodes
- **pN2b**: ≥7 positive regional lymph nodes

### M Category (Distant Metastasis)
- **M0**: No distant metastasis
- **M1a**: Metastasis confined to one organ (liver, lung, ovary, non-regional lymph node) without peritoneal metastasis
- **M1b**: Metastasis in more than one organ or peritoneal metastasis

### AJCC 8th Edition Stage Groups
| Stage | T | N | M |
|-------|---|---|---|
| I | T1-T2 | N0 | M0 |
| IIA | T3 | N0 | M0 |
| IIB | T4a | N0 | M0 |
| IIC | T4b | N0 | M0 |
| IIIA | T1-T2 | N1 | M0 |
| IIIA | T1 | N2a | M0 |
| IIIB | T3-T4a | N1 | M0 |
| IIIB | T2-T3 | N2a | M0 |
| IIIB | T1-T2 | N2b | M0 |
| IIIC | T4a | N2a | M0 |
| IIIC | T3-T4a | N2b | M0 |
| IIIC | T4b | N1-N2 | M0 |
| IVA | Any T | Any N | M1a |
| IVB | Any T | Any N | M1b |

## Interpretation
- Stage I: Excellent prognosis; surgery alone is typically curative
- Stage II: Consider adjuvant chemotherapy for high-risk features (T4, inadequate lymph node sampling, perforation, positive margins, lymphovascular invasion, perineural invasion)
- Stage III: Adjuvant chemotherapy is standard; MMR/MSI status guides regimen selection
- Stage IV: Systemic chemotherapy ± targeted therapy; consider metastasectomy for resectable disease
- dMMR/MSI-H tumors have better prognosis in early stages but may not benefit from 5-FU alone
- Elevated CEA postoperatively suggests residual or recurrent disease

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>


## References
- AJCC Cancer Staging Manual, 8th Edition (2017)
- Amin MB, Edge SB, Greene FL, et al., eds. Springer; 2017.
- NCCN Clinical Practice Guidelines in Oncology: Colon Cancer