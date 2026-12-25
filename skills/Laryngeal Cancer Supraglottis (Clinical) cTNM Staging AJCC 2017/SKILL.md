---
name: Laryngeal Cancer: Supraglottis (Clinical)
description: Clinical TNM staging for supraglottic laryngeal cancer based on AJCC 8th Edition (2017)
inputs:
  - name: patient_id
    type: string
    description: Patient identifier for EHR data retrieval
outputs:
  - name: cT
    type: string
    description: Clinical T category (cT0, cT1, cT2, cT3, cT4a, cT4b, cTX)
  - name: cN
    type: string
    description: Clinical N category (cN0, cN1, cN2a, cN2b, cN2c, cN3a, cN3b, cNX)
  - name: cM
    type: string
    description: Clinical M category (cM0, cM1, cMX)
  - name: clinical_stage
    type: string
    description: Overall clinical stage group
---

# Laryngeal Cancer: Supraglottis (Clinical)

## Description
Clinical TNM staging calculator for supraglottic laryngeal cancer based on the AJCC Cancer Staging Manual, 8th Edition (2017). This tool determines the clinical T, N, and M categories and overall stage group for tumors originating in the supraglottis (epiglottis, aryepiglottic folds [laryngeal aspect], false vocal cords, ventricles).

## Clinical Use Case
Used when a patient presents with a confirmed or suspected supraglottic laryngeal carcinoma and clinical staging is needed prior to definitive treatment. Clinical staging is based on physical examination, imaging (CT, MRI, PET/CT), and endoscopic findings.

## Calculation Steps

### Step 1: Determine cT Category
- **cTX**: Primary tumor cannot be assessed
- **cT0**: No evidence of primary tumor in the supraglottis
- **cTis**: Carcinoma in situ
- **cT1**: Tumor limited to one subsite of supraglottis with normal vocal cord mobility
- **cT2**: Tumor invades mucosa of more than one adjacent subsite of supraglottis or glottis or region outside the supraglottis (e.g., mucosa of base of tongue, vallecula, medial wall of pyriform sinus) without fixation of the larynx
- **cT3**: Tumor limited to larynx with vocal cord fixation and/or invades any of the following: postcricoid area, pre-epiglottic space, paraglottic space, and/or inner cortex of thyroid cartilage
- **cT4a**: Moderately advanced local disease — tumor invades through the thyroid cartilage and/or invades tissues beyond the larynx (e.g., trachea, soft tissues of neck, deep extrinsic tongue muscles, strap muscles, thyroid, esophagus)
- **cT4b**: Very advanced local disease — tumor invades prevertebral space, encases carotid artery, or invades mediastinal structures

**Supraglottic subsites**: Suprahyoid epiglottis, infrahyoid epiglottis, aryepiglottic folds (laryngeal aspect), ventricular bands (false cords), ventricular cavities

### Step 2: Determine cN Category
- **cNX**: Regional lymph nodes cannot be assessed
- **cN0**: No regional lymph node metastasis
- **cN1**: Metastasis in a single ipsilateral lymph node, ≤3 cm in greatest dimension, ENE(-)
- **cN2a**: Metastasis in a single ipsilateral lymph node, >3 cm but ≤6 cm, ENE(-); OR a single ipsilateral node ≤3 cm with clinically overt ENE(+)
- **cN2b**: Metastasis in multiple ipsilateral lymph nodes, ≤6 cm, ENE(-)
- **cN2c**: Metastasis in bilateral or contralateral lymph nodes, ≤6 cm, ENE(-)
- **cN3a**: Metastasis in a lymph node >6 cm, ENE(-)
- **cN3b**: Metastasis in any node(s) with clinically overt ENE(+)

### Step 3: Determine cM Category
- **cM0**: No distant metastasis
- **cM1**: Distant metastasis present

### Step 4: Assign Clinical Stage Group
| Stage | cT | cN | cM |
|-------|----|----|----|
| 0 | Tis | N0 | M0 |
| I | T1 | N0 | M0 |
| II | T2 | N0 | M0 |
| III | T3 | N0 | M0 |
| III | T1-3 | N1 | M0 |
| IVA | T4a | N0-N1 | M0 |
| IVA | T1-4a | N2 | M0 |
| IVB | T4b | Any N | M0 |
| IVB | Any T | N3 | M0 |
| IVC | Any T | Any N | M1 |

## Interpretation
- Early stage (I–II) supraglottic tumors may be candidates for voice-preserving treatments (radiation or conservative surgery such as supraglottic laryngectomy)
- Stage III tumors typically require combined-modality therapy
- Stage IV tumors often require multimodal treatment including surgery, radiation, and systemic therapy
- Involvement of more than one supraglottic subsite upstages to T2 even without vocal cord impairment
- Pre-epiglottic space invasion or paraglottic space invasion upstages to T3
- Vocal cord fixation upstages to T3
- Supraglottic cancers have a rich lymphatic network, making nodal metastasis more common than in glottic cancers

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>


## References
American Joint Committee on Cancer (AJCC). AJCC Cancer Staging Manual. 8th edition. New York: Springer; 2017.