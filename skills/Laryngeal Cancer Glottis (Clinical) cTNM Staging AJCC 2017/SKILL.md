---
name: Laryngeal Cancer: Glottis (Clinical)
description: Clinical TNM staging for glottic laryngeal cancer based on AJCC 8th Edition (2017)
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
    description: Clinical N category (cN0, cN1, cN2a, cN2b, cN2c, cN3, cNX)
  - name: cM
    type: string
    description: Clinical M category (cM0, cM1, cMX)
  - name: clinical_stage
    type: string
    description: Overall clinical stage group
---

# Laryngeal Cancer: Glottis (Clinical)

## Description
Clinical TNM staging calculator for glottic laryngeal cancer based on the AJCC Cancer Staging Manual, 8th Edition (2017). This tool determines the clinical T, N, and M categories and overall stage group for tumors originating in the glottis (true vocal cords, anterior and posterior commissures).

## Clinical Use Case
Used when a patient presents with a confirmed or suspected glottic laryngeal carcinoma and clinical staging is needed prior to definitive treatment. Clinical staging is based on physical examination, imaging (CT, MRI, PET/CT), and endoscopic findings.

## Calculation Steps

### Step 1: Determine cT Category
- **cTX**: Primary tumor cannot be assessed
- **cT0**: No evidence of primary tumor in the glottis
- **cT1**: Tumor limited to vocal cord(s) (may involve anterior or posterior commissure); normal vocal cord mobility
- **cT2**: Tumor extends to supraglottis and/or subglottis, OR tumor with impaired vocal cord mobility
- **cT3**: Tumor limited to the larynx with vocal cord fixation and/or invasion of paraglottic space and/or inner cortex of thyroid cartilage
- **cT4a**: Moderately advanced local disease — tumor invades through the outer cortex of the thyroid cartilage and/or invades tissues beyond the larynx (e.g., trachea, soft tissues of neck, deep extrinsic tongue muscles, strap muscles, thyroid, esophagus)
- **cT4b**: Very advanced local disease — tumor invades prevertebral space, encases carotid artery, or invades mediastinal structures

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
- Early stage (I–II) tumors may be candidates for voice-preserving treatments (radiation or conservative surgery)
- Stage III tumors typically require combined-modality therapy
- Stage IV tumors often require multimodal treatment including surgery, radiation, and systemic therapy
- Vocal cord fixation (T3) is a critical finding that upstages regardless of tumor size
- When no discrete glottic tumor is identified, assign cT0 and document that glottic primary staging is not applicable

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>


## References
American Joint Committee on Cancer (AJCC). AJCC Cancer Staging Manual. 8th edition. New York: Springer; 2017.