---
name: Laryngeal Cancer: Glottis (Clinical): cTNM Staging | AJCC 2017
description: Clinical TNM staging for glottic laryngeal carcinoma based on AJCC 8th edition (2017) criteria
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR system
outputs:
  - name: cT_category
    type: string
    description: Clinical T category (cTis, cT1, cT2, cT3, cT4a, cT4b)
  - name: cN_category
    type: string
    description: Clinical N category (cN0, cN1, cN2a, cN2b, cN2c, cN3)
  - name: cM_category
    type: string
    description: Clinical M category (cM0, cM1)
  - name: clinical_stage
    type: string
    description: Overall clinical stage group
---

# Laryngeal Cancer: Glottis (Clinical): cTNM Staging | AJCC 2017

## Description
Clinical TNM staging for glottic (true vocal cord) laryngeal squamous cell carcinoma based on AJCC Cancer Staging Manual, 8th Edition (2017). This calculator determines the clinical T, N, and M categories and overall stage group based on clinical and radiographic findings prior to surgical resection.

## Clinical Use Case
This calculator is used when a patient presents with a glottic laryngeal primary tumor and clinical staging is needed based on physical examination, endoscopy, and imaging findings. It is particularly relevant when a supraglottic tumor shows vocal cord fixation, requiring restaging under the glottic subsite.

## Calculation Steps

### Clinical T Category (Glottis)
- **cTis**: Carcinoma in situ
- **cT1**: Tumor limited to the vocal cord(s) (may involve anterior or posterior commissure) with normal mobility
- **cT2**: Tumor extends to supraglottis and/or subglottis, and/or with impaired vocal cord mobility
- **cT3**: Tumor limited to the larynx with vocal cord fixation and/or invades paraglottic space, and/or inner cortex of the thyroid cartilage
- **cT4a**: Tumor invades through the outer cortex of the thyroid cartilage and/or invades tissues beyond the larynx (trachea, soft tissues of neck including deep/extrinsic muscle of the tongue, strap muscles, thyroid, esophagus)
- **cT4b**: Tumor invades prevertebral space, encases carotid artery, or invades mediastinal structures

### Clinical N Category (Larynx)
- **cN0**: No regional lymph node metastasis
- **cN1**: Metastasis in a single ipsilateral lymph node, ≤3 cm in greatest dimension, ENE(-)
- **cN2a**: Metastasis in a single ipsilateral lymph node, >3 cm but ≤6 cm in greatest dimension, ENE(-)
- **cN2b**: Metastasis in multiple ipsilateral lymph nodes, none >6 cm in greatest dimension, ENE(-)
- **cN2c**: Metastasis in bilateral or contralateral lymph nodes, none >6 cm in greatest dimension, ENE(-)
- **cN3a**: Metastasis in a lymph node >6 cm in greatest dimension, ENE(-)
- **cN3b**: Metastasis in any lymph node(s) with clinically overt ENE(+)

### Clinical M Category
- **cM0**: No distant metastasis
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

## Interpretation
- cT3 disease with vocal cord fixation and paraglottic space invasion represents locally advanced disease requiring multimodality treatment consideration
- cN2b with multiple ipsilateral nodes indicates regional disease burden
- Overall stage IVA indicates advanced but potentially curable disease

## References
- AJCC Cancer Staging Manual, 8th Edition (2017), Chapter 11: Larynx
- Amin MB, Edge SB, et al., eds. AJCC Cancer Staging Manual. 8th ed. New York: Springer; 2017

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>
