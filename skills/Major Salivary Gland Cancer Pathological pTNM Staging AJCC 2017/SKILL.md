---
name: Major Salivary Gland Cancer TNM Staging (Pathological): pTNM Staging | AJCC 2017
description: Pathological TNM staging for major salivary gland carcinoma based on AJCC 8th edition (2017) criteria
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR system
outputs:
  - name: pT_category
    type: string
    description: Pathological T category (pT0, pTis, pT1, pT2, pT3, pT4, pTX)
  - name: pN_category
    type: string
    description: Pathological N category (pN0, pN1, pN2a, pN2b, pN2c, pN3a, pN3b, pNX)
  - name: pM_category
    type: string
    description: Pathological M category (cM0, cM1)
  - name: pathological_stage
    type: string
    description: Overall pathological stage group
---

# Major Salivary Gland Cancer TNM Staging (Pathological): pTNM Staging | AJCC 2017

## Description
Pathological TNM staging for major salivary gland (parotid, submandibular, sublingual) carcinoma based on AJCC Cancer Staging Manual, 8th Edition (2017). This calculator determines the pathological T, N, and M categories and overall stage group based on surgical pathology findings after resection.

## Clinical Use Case
This calculator is used when a patient has undergone surgical resection for a major salivary gland primary tumor and pathological staging is needed based on the surgical specimen and neck dissection findings. It is also relevant when no salivary gland primary is identified on final workup and a different primary site has been confirmed (e.g., oropharyngeal SCC), in which case pT0 is assigned.

## Calculation Steps

### Pathological T Category (Major Salivary Gland)
- **pTX**: Primary tumor cannot be assessed
- **pT0**: No evidence of primary tumor (no salivary gland carcinoma identified on pathology; may occur when nodal metastases are from a different primary site)
- **pTis**: Carcinoma in situ
- **pT1**: Tumor ≤2 cm in greatest dimension without extraparenchymal extension*
- **pT2**: Tumor >2 cm but ≤4 cm in greatest dimension without extraparenchymal extension*
- **pT3**: Tumor >4 cm and/or with extraparenchymal extension*
- **pT4**: Moderately advanced or very advanced local disease
  - **pT4a**: Tumor invades skin, mandible, ear canal, and/or facial nerve
  - **pT4b**: Tumor invades skull base and/or pterygoid plates and/or encases carotid artery

*Extraparenchymal extension is clinical or macroscopic evidence of invasion of soft tissues. Microscopic evidence alone does not constitute extraparenchymal extension for classification purposes.

### Pathological N Category (Major Salivary Gland)
- **pNX**: Regional lymph nodes cannot be assessed
- **pN0**: No regional lymph node metastasis
- **pN1**: Metastasis in a single ipsilateral lymph node, ≤3 cm in greatest dimension, ENE(-)
- **pN2a**: Metastasis in a single ipsilateral lymph node, >3 cm but ≤6 cm in greatest dimension, ENE(-); OR metastasis in a single ipsilateral lymph node, ≤3 cm in greatest dimension, ENE(+)
- **pN2b**: Metastasis in multiple ipsilateral lymph nodes, none >6 cm in greatest dimension, ENE(-)
- **pN2c**: Metastasis in bilateral or contralateral lymph nodes, none >6 cm in greatest dimension, ENE(-)
- **pN3a**: Metastasis in a lymph node >6 cm in greatest dimension, ENE(-)
- **pN3b**: Metastasis in any lymph node(s) with ENE(+)

### Pathological M Category
- **cM0**: No distant metastasis (M0 is clinical/radiographic by convention)
- **cM1**: Distant metastasis present

### Stage Grouping
| Stage | T | N | M |
|-------|---|---|---|
| 0 | Tis | N0 | M0 |
| I | T1 | N0 | M0 |
| II | T2 | N0 | M0 |
| III | T3 | N0 | M0 |
| IVA | T1-3 | N1 | M0 |
| IVA | T1-3 | N2 | M0 |
| IVB | T4a | N0-2 | M0 |
| IVB | T4b | Any N | M0 |
| IVB | Any T | N3 | M0 |
| IVC | Any T | Any N | M1 |

Note: pT0 does not map to a standard salivary gland stage group. When no primary salivary gland carcinoma is identified on pathology (pT0), the nodal disease should be staged with the true primary site.

## Interpretation
- pT0 with nodal disease indicates that the cervical nodes are metastatic from a different primary site (e.g., oropharyngeal SCC, cutaneous SCC), not from a salivary gland primary
- When pT0 is assigned, overall stage grouping for the major salivary gland subsite is not applicable; the true primary site staging takes precedence
- Extraparenchymal extension must be clinical or macroscopic (not microscopic alone) to upstage to pT3
- ENE (extranodal extension) status is critical for pathological N categorization and impacts stage grouping
- For dual primaries (e.g., parotid carcinoma AND oropharyngeal SCC), each tumor is staged independently. Neck dissection on the contralateral side from the salivary gland primary does not provide pathological nodal staging for the salivary gland primary; pNX is assigned in this scenario
- pTX is assigned when a salivary gland carcinoma is confirmed by diagnosis but specific tumor size and extension data are not available in the pathology records

## References
- AJCC Cancer Staging Manual, 8th Edition (2017), Chapter 8: Major Salivary Glands
- Amin MB, Edge SB, et al., eds. AJCC Cancer Staging Manual. 8th ed. New York: Springer; 2017

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>
