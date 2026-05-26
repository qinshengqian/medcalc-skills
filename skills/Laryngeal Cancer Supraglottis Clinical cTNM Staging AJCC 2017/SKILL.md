---
name: Laryngeal Cancer: Supraglottis (Clinical): cTNM Staging | AJCC 2017
description: Clinical TNM staging for supraglottic laryngeal carcinoma based on AJCC 8th edition (2017) criteria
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
    description: Clinical N category (cN0, cN1, cN2a, cN2b, cN2c, cN3a, cN3b)
  - name: cM_category
    type: string
    description: Clinical M category (cM0, cM1)
  - name: clinical_stage
    type: string
    description: Overall clinical stage group
---

# Laryngeal Cancer: Supraglottis (Clinical): cTNM Staging | AJCC 2017

## Description
Clinical TNM staging for supraglottic laryngeal squamous cell carcinoma based on AJCC Cancer Staging Manual, 8th Edition (2017). This calculator determines the clinical T, N, and M categories and overall stage group based on clinical examination, endoscopy, and imaging findings prior to surgical resection.

## Clinical Use Case
This calculator is used when a patient presents with a supraglottic laryngeal primary tumor and clinical staging is needed. It is appropriate when the primary tumor is located in the supraglottic subsites including the suprahyoid epiglottis, infrahyoid epiglottis, aryepiglottic folds (laryngeal aspect), arytenoids, or ventricular bands (false cords).

## Calculation Steps

### Clinical T Category (Supraglottis)
- **cTis**: Carcinoma in situ
- **cT1**: Tumor limited to one subsite of supraglottis with normal vocal cord mobility
- **cT2**: Tumor invades mucosa of more than one adjacent subsite of supraglottis or glottis or region outside the supraglottis (e.g., mucosa of base of tongue, vallecula, medial wall of pyriform sinus) without fixation of the larynx
- **cT3**: Tumor limited to larynx with vocal cord fixation and/or invades any of the following: postcricoid area, pre-epiglottic space, paraglottic space, and/or inner cortex of thyroid cartilage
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
- cT3 with paraglottic space invasion indicates locally advanced disease with deep extension beyond the mucosa
- cT2 with extension to pyriform sinus mucosa or base of tongue (without fixation) represents intermediate-stage disease
- Vocal cord fixation in supraglottic cancer upgrades to at least T3 regardless of tumor extent
- cN2b with multiple ipsilateral nodes indicates regional disease burden requiring multimodality treatment

## References
- AJCC Cancer Staging Manual, 8th Edition (2017), Chapter 11: Larynx
- Amin MB, Edge SB, et al., eds. AJCC Cancer Staging Manual. 8th ed. New York: Springer; 2017

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>