---
name: Nasopharyngeal Cancer TNM Staging
description: Clinical TNM staging for nasopharyngeal carcinoma using AJCC 8th edition (2017) criteria
inputs:
  - name: patient_id
    type: string
    description: Patient identifier used to retrieve clinical data from the EHR
outputs:
  - name: t_category
    type: string
    description: Clinical T category (T0, T1, T2, T3, T4, or Not Applicable)
  - name: n_category
    type: string
    description: Clinical N category (N0, N1, N2, N3, or Not Applicable)
  - name: m_category
    type: string
    description: Clinical M category (M0, M1, or Not Applicable)
  - name: stage_group
    type: string
    description: Overall clinical stage group (0, I, II, III, IVA, IVB, IVC, or Not Applicable)
  - name: reasoning
    type: string
    description: Detailed clinical reasoning for the assigned categories
---

# Nasopharyngeal Cancer TNM Staging

## Description
Clinical TNM staging calculator for nasopharyngeal carcinoma (NPC) based on the AJCC Cancer Staging Manual, 8th Edition (2017). This staging system applies to epithelial tumors of the nasopharynx and uses unique N-category criteria distinct from other head and neck cancers.

## Clinical Use Case
Use this calculator when a patient's primary malignancy is located in the nasopharynx, or when evaluating whether cervical lymphadenopathy with an occult primary could represent nasopharyngeal carcinoma. This staging is NOT applicable when the primary tumor is confirmed at another head and neck subsite (e.g., oropharynx, hypopharynx, larynx, oral cavity).

## Calculation Steps

### Step 1: Confirm Nasopharyngeal Primary
- Review imaging (CT, MRI, PET/CT) for nasopharyngeal tumor
- Review endoscopy/panendoscopy findings
- Review pathology/diagnosis records
- If no nasopharyngeal primary is identified and another primary site is confirmed, staging is Not Applicable

### Step 2: Determine T Category (Primary Tumor)
- **T0**: No evidence of primary tumor (e.g., occult primary with nodal metastasis only)
- **T1**: Tumor confined to nasopharynx, or extends to oropharynx and/or nasal cavity without parapharyngeal extension
- **T2**: Tumor with parapharyngeal extension (posterolateral infiltration beyond pharyngobasilar fascia)
- **T3**: Tumor with infiltration of bony structures of skull base and/or paranasal sinuses
- **T4**: Tumor with intracranial extension and/or involvement of cranial nerves, hypopharynx, orbit, infratemporal fossa, or masticator space

### Step 3: Determine N Category (Regional Lymph Nodes)
- **N0**: No regional lymph node metastasis
- **N1**: Unilateral metastasis in cervical lymph node(s) and/or unilateral or bilateral retropharyngeal lymph nodes, ≤6 cm in greatest dimension, above the caudal border of cricoid cartilage
- **N2**: Bilateral metastasis in cervical lymph node(s), ≤6 cm in greatest dimension, above the caudal border of cricoid cartilage
- **N3**: Metastasis in lymph node(s) >6 cm in greatest dimension and/or below the caudal border of cricoid cartilage

### Step 4: Determine M Category (Distant Metastasis)
- **M0**: No distant metastasis
- **M1**: Distant metastasis

### Step 5: Assign Stage Group
| Stage | T | N | M |
|-------|---|---|---|
| 0 | Tis | N0 | M0 |
| I | T1 | N0 | M0 |
| II | T0 | N1 | M0 |
| II | T1 | N1 | M0 |
| II | T2 | N0–N1 | M0 |
| III | T0 | N2 | M0 |
| III | T1–2 | N2 | M0 |
| III | T3 | N0–2 | M0 |
| IVA | T4 | N0–2 | M0 |
| IVB | Any T | N3 | M0 |
| IVC | Any T | Any N | M1 |

## Interpretation
- Early stage (I–II): Tumor confined to nasopharynx or with limited local/parapharyngeal extension; treatment is primarily radiotherapy ± chemotherapy
- Locoregionally advanced (III–IVA): Skull base invasion or more extensive local disease with or without moderate nodal burden; concurrent chemoradiation is standard
- Very advanced (IVB–IVC): Extensive nodal disease or distant metastasis; systemic therapy consideration with palliative intent for M1
- The NPC N-classification is unique and differs from other head and neck sites: it emphasizes laterality (unilateral vs. bilateral) rather than number or size of nodes alone

## How to Run
bash
python "Nasopharyngeal Cancer TNM Staging AJCC 2017/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. American Joint Committee on Cancer (AJCC). AJCC Cancer Staging Manual. 8th edition. New York: Springer; 2017.
2. Pan JJ, et al. Ninth Version AJCC/UICC TNM Staging of Nasopharyngeal Carcinoma. JAMA Oncol. 2024.
