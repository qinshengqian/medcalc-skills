---
name: Maxillary Sinus Cancer (Pathological)
description: Pathological TNM staging for maxillary sinus cancer based on AJCC 8th edition (2017). Determines pT, pN, pM categories and stage group from pathology resection specimens.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR database
outputs:
  - name: pT
    type: string
    description: Pathological T category (pTis, pT1, pT2, pT3, pT4a, pT4b, or N/A if not applicable)
  - name: pN
    type: string
    description: Pathological N category (pN0, pN1, pN2, pN3, or N/A if not applicable)
  - name: pM
    type: string
    description: Pathological M category (pM0, pM1, or N/A if not applicable)
  - name: stage_group
    type: string
    description: Overall pathological stage group (Stage 0, I, II, III, IVA, IVB, IVC, or N/A)
  - name: applicability_note
    type: string
    description: Explanation of whether pathological staging is applicable for this site
---

# Maxillary Sinus Cancer (Pathological)

## Description
Pathological TNM staging for maxillary sinus carcinoma per AJCC Cancer Staging Manual, 8th edition (2017). This calculator evaluates resection specimen pathology to assign pT, pN, and pM categories.

## Clinical Use Case
Used when a patient has undergone surgical resection of a maxillary sinus malignancy and final pathology is available. Pathological staging is only applicable when a resection specimen is obtained.

## Calculation Steps

### Step 1: Determine if pathological staging is applicable
- If no surgical resection was performed for the maxillary sinus lesion, pathological staging is NOT applicable (clinical staging should be used instead).
- If the lesion was only biopsied (not resected), pathological staging is NOT applicable.
- If the resection specimen shows only carcinoma in situ with no invasive component, pT = pTis.

### Step 2: Determine pT (Primary Tumor)
- **pTis**: Carcinoma in situ only (non-invasive)
- **pT1**: Tumor limited to maxillary sinus mucosa; no erosion or destruction of bone
- **pT2**: Tumor causing bone erosion or destruction including extension into hard palate and/or middle nasal meatus, except extension to posterior wall of maxillary sinus and pterygoid plates
- **pT3**: Tumor invading any of the following: bone of posterior wall of maxillary sinus, subcutaneous tissues, floor or medial wall of orbit, pterygoid fossa, ethmoid sinuses
- **pT4a**: Moderately advanced local disease - tumor invading anterior orbital contents, skin of cheek, pterygoid plates, infratemporal fossa, cribriform plate, sphenoid or frontal sinuses
- **pT4b**: Very advanced local disease - tumor invading orbital apex, dura, brain, middle cranial fossa, cranial nerves other than maxillary division of trigeminal nerve (V2), nasopharynx, or clivus

### Step 3: Determine pN (Regional Lymph Nodes)
- **pN0**: No regional lymph node metastasis
- **pN1**: Metastasis in a single ipsilateral lymph node, ≤3 cm in greatest dimension, ENE negative
- **pN2**: Metastasis as follows:
  - pN2a: Metastasis in a single ipsilateral node >3 cm but ≤6 cm, ENE negative
  - pN2b: Metastasis in multiple ipsilateral nodes, none >6 cm, ENE negative
  - pN2c: Metastasis in bilateral or contralateral nodes, none >6 cm, ENE negative
  - pN2 (ENE positive): Metastasis in single ipsilateral node ≤3 cm with ENE positive, OR single ipsilateral node >3 cm but ≤6 cm with ENE positive
- **pN3**: Metastasis in a lymph node >6 cm, OR any node with ENE positive if >3 cm

### Step 4: Determine pM (Distant Metastasis)
- **pM0**: No distant metastasis
- **pM1**: Distant metastasis present

### Step 5: Stage Grouping
| Stage | T | N | M |
|-------|---|---|---|
| Stage 0 | Tis | N0 | M0 |
| Stage I | T1 | N0 | M0 |
| Stage II | T2 | N0 | M0 |
| Stage III | T3 | N0 | M0 | T1-T3 | N1 | M0 |
| Stage IVA | T4a | N0-N1 | M0 | T1-T4a | N2 | M0 |
| Stage IVB | T4b | Any N | M0 | Any T | N3 | M0 |
| Stage IVC | Any T | Any N | M1 |

## Interpretation
- When a maxillary sinus lesion is carcinoma in situ (CIS) without invasive component on resection, the pathological stage is pTis pN0 pM0 (Stage 0).
- When no resection specimen is available (biopsy only, or lesion not surgically treated), pathological staging is NOT applicable; clinical staging should be used.
- In patients with multiple synchronous primaries, each site is staged independently per its own TNM schema.

## References
American Joint Committee on Cancer (AJCC). AJCC Cancer Staging Manual. 8th edition. New York: Springer; 2017.

## How to Run
bash
python Maxillary Sinus Cancer (Pathological)/scripts/main.py --patient_id <PATIENT_ID>
