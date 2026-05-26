---
name: Major Salivary Gland Cancer TNM Staging (Pathological)
description: Pathological TNM staging for major salivary gland carcinomas (parotid, submandibular, sublingual) per AJCC 8th Edition (2017), with detection of T4a/T4b criteria from imaging and pathological N data from surgical pathology. Automatically detects benign neoplasms (e.g., Warthin tumor) and reports staging as not applicable.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier used to query EHR data for pathology and imaging findings
outputs:
  - name: pT
    type: string
    description: Pathological T category (pT1, pT2, pT3, pT4a, pT4b) or 'Not applicable - benign neoplasm' if benign
  - name: pN
    type: string
    description: Pathological N category (pN0, pN1, pN2a, pN2b, pN2c, pN3a, pN3b) or 'Not applicable - benign neoplasm' if benign
  - name: pM
    type: string
    description: Pathological M category (pM0, pM1) or 'Not applicable - benign neoplasm' if benign
  - name: stage_group
    type: string
    description: Overall pathological stage group (0, I, II, III, IVA, IVB, IVC) or 'Not applicable - benign neoplasm' if benign
  - name: is_benign
    type: boolean
    description: Whether the salivary gland specimen is benign (true) or malignant (false)
  - name: benign_diagnosis
    type: string
    description: Name of the benign diagnosis if is_benign is true
---

# Major Salivary Gland Cancer TNM Staging (Pathological)

## Description
This calculator assigns pathological TNM staging for major salivary gland carcinomas (parotid, submandibular, and sublingual glands) according to the AJCC Cancer Staging Manual, 8th Edition (2017). Pathological staging is based on data from surgical resection specimens including tumor size, presence or absence of extraparenchymal extension, lymph node involvement from neck dissection, and distant metastasis status.

**Important**: The AJCC TNM staging system for major salivary gland cancer applies ONLY to malignant neoplasms (carcinomas). If the surgical pathology identifies a benign salivary gland neoplasm (e.g., Warthin tumor, pleomorphic adenoma, oncocytoma), the calculator will detect this and report that pathological staging is not applicable, since benign tumors are not staged under this system. This is clinically relevant because a parotid mass initially suspected to be malignant may prove benign on final pathology, and nodal metastases in such cases typically derive from a separate primary site (e.g., HPV-mediated oropharyngeal carcinoma).

## Clinical Use Case
Used after surgical resection of a major salivary gland carcinoma to assign definitive pathological staging. This is critical for prognosis, adjuvant therapy decisions, and cancer registry reporting. Pathological staging supersedes clinical staging when available.

If the resected salivary gland specimen proves to be benign on final pathology, the calculator will flag this and indicate that TNM staging does not apply. This prevents inappropriate staging of benign entities and alerts the clinician to seek the true primary site for any nodal metastases present.

## Calculation Steps

### Step 1: Determine pT Category
- **pT1**: Tumor ≤2 cm in greatest dimension, without extraparenchymal extension*
- **pT2**: Tumor >2 cm but ≤4 cm in greatest dimension, without extraparenchymal extension*
- **pT3**: Tumor >4 cm and/or with extraparenchymal extension*
- **pT4a**: Tumor invades skin, mandible, ear canal, and/or facial nerve
- **pT4b**: Tumor invades skull base and/or pterygoid plates and/or encases carotid artery

*Extraparenchymal extension is clinical or macroscopic evidence of invasion of soft tissues. Microscopic evidence alone does not constitute extraparenchymal extension for classification purposes.

### Step 2: Determine pN Category (Pathological)
- **pN0**: No regional lymph node metastasis
- **pN1**: Metastasis in a single ipsilateral lymph node, ≤3 cm in greatest dimension, ENE-negative
- **pN2a**: Metastasis in a single ipsilateral lymph node ≤3 cm, ENE-positive; OR single ipsilateral node >3 cm and ≤6 cm, ENE-negative
- **pN2b**: Metastasis in multiple ipsilateral lymph nodes, none >6 cm, ENE-negative
- **pN2c**: Metastasis in bilateral or contralateral lymph nodes, none >6 cm, ENE-negative
- **pN3a**: Metastasis in a lymph node >6 cm, ENE-negative
- **pN3b**: Metastasis in any lymph node(s) with ENE-positive, or single node >3 cm with ENE-positive

### Step 3: Determine pM Category
- **pM0**: No distant metastasis
- **pM1**: Distant metastasis present

### Step 4: Assign Stage Group
| Stage | T | N | M |
|-------|---|---|---|
| 0 | Tis | N0 | M0 |
| I | T1, T2 | N0 | M0 |
| II | T3 | N0 | M0 |
| III | T1, T2, T3 | N1 | M0 |
| IVA | T4a | N0, N1 | M0 |
| IVA | T1, T2, T3, T4a | N2 | M0 |
| IVB | T4b | Any N | M0 |
| IVB | Any T | N3 | M0 |
| IVC | Any T | Any N | M1 |

## Interpretation
- **Stage I**: Early-stage disease confined to the gland with small tumor size; excellent prognosis
- **Stage II**: Locally advanced within the gland (larger size or extraparenchymal extension); still potentially curable with surgery ± radiation
- **Stage III**: Node-positive or T3 disease; adjuvant radiation typically recommended
- **Stage IVA**: Advanced local or regional disease; multimodality therapy required
- **Stage IVB**: Very advanced local or regional disease; often unresectable
- **Stage IVC**: Distant metastasis present; palliative approach

## References
1. American Joint Committee on Cancer (AJCC). AJCC Cancer Staging Manual. 8th edition. New York: Springer; 2017.
2. Amin MB, Edge SB, Greene FL, et al., eds. AJCC Cancer Staging Manual. 8th ed. New York, NY: Springer International Publishing; 2017.

## How to Run
bash
python Major Salivary Gland Cancer TNM Staging (Pathological)/scripts/main.py --patient_id <PATIENT_ID>
