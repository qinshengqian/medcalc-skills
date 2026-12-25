---
name: Maxillary Sinus Cancer (Clinical)
description: Clinical TNM staging for maxillary sinus carcinoma based on AJCC 8th edition (2017) criteria. Determines cT, cN, cM categories and overall stage group.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to query EHR data for clinical staging information.
outputs:
  - name: cT_category
    type: string
    description: Clinical T category (Tis, T1, T2, T3, T4a, T4b) for the maxillary sinus primary tumor.
  - name: cN_category
    type: string
    description: Clinical N category (N0, N1, N2, N3) for regional lymph node involvement.
  - name: cM_category
    type: string
    description: Clinical M category (M0, M1) for distant metastasis.
  - name: stage_group
    type: string
    description: Overall AJCC stage group (Stage 0, I, II, III, IVA, IVB, IVC).
---

# Maxillary Sinus Cancer (Clinical)

## Description
This calculator determines the clinical TNM stage for maxillary sinus carcinoma according to the AJCC Cancer Staging Manual, 8th Edition (2017). It integrates imaging findings, endoscopic evaluation, and pathology results to assign cT, cN, cM categories and the overall stage group.

## Clinical Use Case
Used when a patient is diagnosed with maxillary sinus carcinoma and clinical staging is needed to guide treatment decisions (surgical vs. non-surgical management, radiation planning, clinical trial eligibility).

## Calculation Steps

### Step 1: Determine cT Category
- **Tis**: Carcinoma in situ (confined to mucosal epithelium, no invasion)
- **T1**: Tumor limited to maxillary sinus mucosa; no erosion or destruction of bone
- **T2**: Tumor causing bone erosion or destruction including extension into hard palate and/or middle nasal meatus, except extension to posterior wall of maxillary sinus and pterygoid plates
- **T3**: Tumor invading any of the following: bone of posterior wall of maxillary sinus, subcutaneous tissues, floor or medial wall of orbit, pterygoid fossa, ethmoid sinuses
- **T4a**: Moderately advanced local disease - tumor invading anterior orbital contents, skin of cheek, pterygoid plates, infratemporal fossa, cribriform plate, sphenoid or frontal sinuses
- **T4b**: Very advanced local disease - tumor invading orbital apex, dura, brain, middle cranial fossa, cranial nerves other than maxillary division of trigeminal nerve (V2), nasopharynx, or clivus

### Step 2: Determine cN Category
- **N0**: No regional lymph node metastasis
- **N1**: Metastasis in a single ipsilateral lymph node, ≤3 cm in greatest dimension
- **N2a**: Metastasis in a single ipsilateral lymph node, >3 cm but ≤6 cm
- **N2b**: Metastasis in multiple ipsilateral lymph nodes, none >6 cm
- **N2c**: Metastasis in bilateral or contralateral lymph nodes, none >6 cm
- **N3**: Metastasis in a lymph node >6 cm in greatest dimension

### Step 3: Determine cM Category
- **M0**: No distant metastasis
- **M1**: Distant metastasis present

### Step 4: Assign Stage Group
| Stage | T | N | M |
|-------|---|---|---|
| Stage 0 | Tis | N0 | M0 |
| Stage I | T1 | N0 | M0 |
| Stage II | T2 | N0 | M0 |
| Stage III | T3 | N0 | M0 OR T1-T3 | N1 | M0 |
| Stage IVA | T4a | N0-N1 | M0 OR T1-T4a | N2 | M0 |
| Stage IVB | T4b | Any N | M0 OR Any T | N3 | M0 |
| Stage IVC | Any T | Any N | M1 |

## Interpretation
- **Stage 0 (Tis)**: Carcinoma in situ confined to mucosa; typically managed with local excision or radiation. No evidence of invasion beyond the epithelium.
- **Stage I-II**: Early-stage disease limited to maxillary sinus with possible bone erosion; generally surgically resectable.
- **Stage III**: Locally advanced or early nodal disease; combined modality therapy often indicated.
- **Stage IVA**: Moderately advanced disease; may require extensive surgery with reconstruction plus adjuvant therapy.
- **Stage IVB**: Very advanced local disease or bulky nodal disease; often unresectable, primary non-surgical management.
- **Stage IVC**: Distant metastasis present; systemic therapy focused.

## References
- American Joint Committee on Cancer (AJCC). AJCC Cancer Staging Manual. 8th edition. New York: Springer; 2017.
- Amin MB, Edge SB, Greene FL, et al., eds. AJCC Cancer Staging Manual. 8th ed. New York, NY: Springer; 2017.

## How to Run
bash
python Maxillary Sinus Cancer (Clinical)/scripts/main.py --patient_id <PATIENT_ID>
