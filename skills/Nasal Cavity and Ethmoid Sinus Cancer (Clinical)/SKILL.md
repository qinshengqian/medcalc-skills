---
name: Nasal Cavity and Ethmoid Sinus Cancer (Clinical)
description: Clinical TNM staging for nasal cavity and ethmoid sinus cancer based on AJCC Cancer Staging Manual 8th Edition (2017)
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR database
outputs:
  - name: clinical_T
    type: string
    description: Clinical primary tumor classification (cT1-cT4b, cTX, cT0, cTis)
  - name: clinical_N
    type: string
    description: Clinical regional lymph node classification (cN0-cN3, cNX)
  - name: clinical_M
    type: string
    description: Clinical distant metastasis classification (cM0, cM1)
  - name: stage_group
    type: string
    description: Overall clinical stage group (0, I, II, III, IVA, IVB, IVC)
---

# Nasal Cavity and Ethmoid Sinus Cancer (Clinical)

## Description
This calculator determines the clinical TNM stage group for nasal cavity and ethmoid sinus carcinoma using the AJCC Cancer Staging Manual, 8th Edition (2017). Staging is based on the anatomical extent of disease assessed through clinical examination, imaging (CT, MRI, PET/CT), and endoscopic evaluation prior to any definitive surgical treatment.

## Clinical Use Case
Used for initial staging of newly diagnosed or suspected nasal cavity and ethmoid sinus malignancies prior to treatment. This is particularly relevant in the workup of unknown primary head and neck cancers where a sinonasal origin is being considered, as well as for patients presenting with sinonasal symptoms or imaging abnormalities.

## Calculation Steps

### Step 1: Determine Clinical T (cT)
Based on clinical and imaging assessment of the primary tumor extent:
- **cTX**: Primary tumor cannot be assessed
- **cT0**: No evidence of primary tumor
- **cTis**: Carcinoma in situ
- **cT1**: Tumor limited to one subsite of nasal cavity or ethmoid sinus, with or without bony invasion
- **cT2**: Tumor involves two subsites in a single site or extends to involve an adjacent site within the nasoethmoidal complex, with or without bony invasion
- **cT3**: Tumor extends to involve the medial wall or floor of the orbit, maxillary sinus, palate, or cribriform plate
- **cT4a**: Moderately advanced local disease — tumor involves anterior orbital contents, skin of nose or cheek, minimal extension to anterior cranial fossa, pterygoid plates, sphenoid or frontal sinuses
- **cT4b**: Very advanced local disease — tumor involves orbital apex, dura, brain, middle cranial fossa, cranial nerves other than V2, nasopharynx, or clivus

### Step 2: Determine Clinical N (cN)
Based on clinical and imaging assessment of regional cervical lymph nodes:
- **cNX**: Regional lymph nodes cannot be assessed
- **cN0**: No regional lymph node metastasis
- **cN1**: Metastasis in a single ipsilateral lymph node, ≤3 cm in greatest dimension
- **cN2a**: Metastasis in a single ipsilateral lymph node >3 cm but ≤6 cm
- **cN2b**: Metastasis in multiple ipsilateral lymph nodes, none >6 cm
- **cN2c**: Metastasis in bilateral or contralateral lymph nodes, none >6 cm
- **cN3**: Metastasis in a lymph node >6 cm in greatest dimension

### Step 3: Determine Clinical M (cM)
Based on clinical and imaging assessment for distant metastases:
- **cM0**: No distant metastasis
- **cM1**: Distant metastasis present

### Step 4: Assign Stage Group
| Stage | cT | cN | cM |
|-------|----|----|----|
| 0 | Tis | N0 | M0 |
| I | T1 | N0 | M0 |
| II | T2 | N0 | M0 |
| III | T3 | N0 | M0 |
| III | T1–T3 | N1 | M0 |
| IVA | T1–T3 | N2 | M0 |
| IVA | T4a | N0–N2 | M0 |
| IVB | T4b | Any N | M0 |
| IVB | Any T | N3 | M0 |
| IVC | Any T | Any N | M1 |

## Interpretation
- **Stage 0–I**: Early-stage disease confined to the nasal cavity/ethmoid without nodal involvement; generally amenable to single-modality treatment (surgery or radiation).
- **Stage II–III**: Locally advanced disease; often requires combined-modality therapy.
- **Stage IVA**: Moderately advanced disease with either significant local invasion or nodal involvement; requires multimodality treatment.
- **Stage IVB**: Very advanced disease that is typically considered unresectable; treatment is usually chemoradiation or palliative.
- **Stage IVC**: Distant metastases present; systemic therapy is the mainstay.

## Important Considerations for Unknown Primary Workup
When considering a sinonasal primary in the setting of cervical lymphadenopathy with no obvious mucosal lesion:
- A cT0 classification applies if no primary tumor can be identified clinically or on imaging
- Level II nodal metastases are anatomically compatible with drainage from the nasopharynx, oropharynx, and nasal cavity
- The absence of any sinonasal abnormality on both endoscopy and CT/PET effectively excludes a sinonasal primary, making the staging academic rather than clinically actionable

## References
- American Joint Committee on Cancer (AJCC). AJCC Cancer Staging Manual. 8th edition. New York: Springer; 2017.
- Amin MB, Edge SB, Greene FL, et al., eds. AJCC Cancer Staging Manual. 8th ed. New York, NY: Springer; 2017.

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>
