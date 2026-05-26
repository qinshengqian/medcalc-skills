---
name: Lip and Oral Cavity Cancer (Clinical) TNM Staging
description: Clinical TNM staging for lip and oral cavity carcinoma based on AJCC 8th edition (2017)
inputs:
  - name: tumor_size_cm
    type: float
    description: Greatest dimension of the primary tumor in centimeters; use 0 if no primary tumor identified
  - name: depth_of_invasion_mm
    type: float
    description: Depth of invasion in millimeters; use 0 if no primary tumor identified or cannot be assessed
  - name: tumor_status
    type: string
    description: "One of: 'no_evidence' (T0), 'in_situ' (Tis), 'invasive' (use size/DOI), 'cannot_assess' (TX)"
  - name: cortical_bone_invasion
    type: boolean
    description: Tumor invades through cortical bone of mandible or maxilla
  - name: maxillary_sinvasion
    type: boolean
    description: Tumor involves maxillary sinus
  - name: skin_of_face_invasion
    type: boolean
    description: Tumor invades skin of face (for lip primary) or deep/extrinsic muscle invasion
  - name: masticator_space_invasion
    type: boolean
    description: Tumor invades masticator space
  - name: pterygoid_plates_invasion
    type: boolean
    description: Tumor invades pterygoid plates
  - name: skull_base_invasion
    type: boolean
    description: Tumor invades skull base
  - name: ica_encasement
    type: boolean
    description: Tumor encases internal carotid artery
  - name: node_laterality
    type: string
    description: "One of: 'none', 'ipsilateral', 'contralateral', 'bilateral'"
  - name: number_of_positive_nodes
    type: string
    description: "One of: 'none', 'single', 'multiple'"
  - name: largest_node_cm
    type: float
    description: Size of largest positive node in centimeters; use 0 if no nodal disease
  - name: clinical_ene
    type: boolean
    description: Clinically overt extranodal extension present
  - name: distant_metastasis
    type: boolean
    description: Evidence of distant metastasis
outputs:
  - name: cT
    type: string
    description: Clinical T category
  - name: cN
    type: string
    description: Clinical N category
  - name: cM
    type: string
    description: Clinical M category
  - name: clinical_stage
    type: string
    description: Overall clinical stage group
---

# Lip and Oral Cavity Cancer (Clinical) TNM Staging

## Description
Clinical TNM staging for carcinomas of the lip and oral cavity using the AJCC Cancer Staging Manual, 8th edition (2017). This system applies to squamous cell carcinomas and minor salivary gland carcinomas of the lip (vermilion surface and mucosa) and oral cavity (mucosal lip, buccal mucosa, lower alveolar ridge, upper alveolar ridge, retromolar gingiva, floor of mouth, hard palate, oral tongue).

## Clinical Use Case
Used to stage newly diagnosed lip and oral cavity cancers based on clinical examination, imaging, and endoscopic findings prior to definitive surgical or non-surgical treatment. Essential for prognosis estimation, treatment planning, and clinical trial eligibility.

## Calculation Steps

### Clinical T Category
1. If tumor cannot be assessed → TX
2. If no evidence of primary tumor → T0
3. If carcinoma in situ → Tis
4. If tumor invades masticator space, pterygoid plates, skull base, or encases ICA → T4b
5. If tumor invades cortical bone, maxillary sinus, or skin of face → T4a
6. For invasive tumors, use size and depth of invasion (DOI):
   - T1: Tumor ≤2 cm AND DOI ≤5 mm
   - T2: Tumor ≤2 cm AND DOI >5–10 mm; OR Tumor >2–4 cm AND DOI ≤10 mm
   - T3: Tumor >2–4 cm AND DOI >10 mm; OR Tumor >4 cm AND DOI ≤10 mm
   - T4a: (covered above)

### Clinical N Category
1. If nodes cannot be assessed → NX
2. If no nodal metastasis → N0
3. If any node with clinically overt ENE → N3b
4. If any node >6 cm (ENE-negative) → N3a
5. If bilateral or contralateral nodes, all ≤6 cm, ENE-negative → N2c
6. If multiple ipsilateral nodes, all ≤6 cm, ENE-negative → N2b
7. If single ipsilateral node >3–6 cm, ENE-negative → N2a
8. If single ipsilateral node ≤3 cm, ENE-negative → N1

### Clinical M Category
- M0: No distant metastasis
- M1: Distant metastasis present

### Stage Grouping
| Stage | T | N | M |
|-------|---|---|---|
| 0 | Tis | N0 | M0 |
| I | T1 | N0 | M0 |
| II | T2 | N0 | M0 |
| III | T3 | N0 | M0; T1-3 | N1 | M0 |
| IVA | T4a | N0-1 | M0; T1-4a | N2 | M0 |
| IVB | T4b | Any N | M0; Any T | N3 | M0 |
| IVC | Any T | Any N | M1 |

## Interpretation
- Early stage (I-II): Generally amenable to single-modality treatment (surgery or radiation)
- Stage III-IVA: Often requires combined-modality treatment
- Stage IVB: Typically considered locally advanced/unresectable; systemic therapy often included
- Stage IVC: Metastatic disease; systemic therapy is mainstay

## References
- American Joint Committee on Cancer. AJCC Cancer Staging Manual. 8th ed. New York: Springer; 2017.
- Amin MB, Edge SB, et al., eds. AJCC Cancer Staging Manual. 8th ed. Springer; 2017.

## How to Run
bash
python Lip\ and\ Oral\ Cavity\ Cancer\ Clinical\ TNM\ Staging\ AJCC\ 2017/scripts/main.py --patient_id <PATIENT_ID>
