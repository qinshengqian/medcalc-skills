---
name: Laryngeal Cancer: Glottis (Pathological): pTNM Staging | AJCC 2017
description: Pathological TNM staging for glottic laryngeal carcinoma based on AJCC 8th edition (2017) criteria
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR system
outputs:
  - name: pT_category
    type: string
    description: Pathological T category (pT0, pTis, pT1, pT2, pT3, pT4a, pT4b, pTX)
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

# Laryngeal Cancer: Glottis (Pathological): pTNM Staging | AJCC 2017

## Description
Pathological TNM staging for glottic (true vocal cord) laryngeal squamous cell carcinoma based on AJCC Cancer Staging Manual, 8th Edition (2017). This calculator determines the pathological T, N, and M categories and overall stage group based on surgical pathology findings after resection.

## Clinical Use Case
This calculator is used when a patient has undergone surgical resection for a glottic laryngeal primary tumor and pathological staging is needed based on the surgical specimen and neck dissection findings. It is also relevant when a clinically staged glottic tumor requires pathological restaging, or when glottic findings were due to invasion from an adjacent primary site.

## Calculation Steps

### Pathological T Category (Glottis)
- **pTX**: Primary tumor cannot be assessed
- **pT0**: No evidence of primary tumor (no glottic carcinoma identified on pathology; may occur when glottic findings were secondary to invasion from adjacent site)
- **pTis**: Carcinoma in situ
- **pT1**: Tumor limited to the vocal cord(s) (may involve anterior or posterior commissure) with normal mobility
- **pT2**: Tumor extends to supraglottis and/or subglottis, and/or with impaired vocal cord mobility
- **pT3**: Tumor limited to the larynx with vocal cord fixation and/or invades paraglottic space, and/or inner cortex of the thyroid cartilage
- **pT4a**: Tumor invades through the outer cortex of the thyroid cartilage and/or invades tissues beyond the larynx (trachea, soft tissues of neck including deep/extrinsic muscle of the tongue, strap muscles, thyroid, esophagus)
- **pT4b**: Tumor invades prevertebral space, encases carotid artery, or invades mediastinal structures

### Pathological N Category (Larynx)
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
| III | T1-3 | N1 | M0 |
| IVA | T4a | N0 | M0 |
| IVA | T4a | N1 | M0 |
| IVA | T1-4a | N2 | M0 |
| IVB | T4b | Any N | M0 |
| IVB | Any T | N3 | M0 |
| IVC | Any T | Any N | M1 |

Note: pT0 does not map to a standard laryngeal stage group. When no primary glottic carcinoma is identified on pathology (pT0), the glottic findings are attributed to invasion from an adjacent primary site, and the neck nodes should be staged with the true primary site.

## Interpretation
- pT0 with nodal disease indicates that the glottic findings were secondary to an adjacent primary (e.g., hypopharyngeal carcinoma invading the larynx)
- pN1 with a single ipsilateral node ≤3 cm and ENE(-) indicates limited regional disease
- When pT0 is assigned, overall stage grouping for the glottic subsite is not applicable; the true primary site staging takes precedence
- ENE (extranodal extension) status is critical for pathological N categorization and impacts stage grouping

## References
- AJCC Cancer Staging Manual, 8th Edition (2017), Chapter 11: Larynx
- Amin MB, Edge SB, et al., eds. AJCC Cancer Staging Manual. 8th ed. New York: Springer; 2017

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>