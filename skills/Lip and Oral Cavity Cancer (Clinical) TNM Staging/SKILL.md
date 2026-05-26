---
name: Lip and Oral Cavity Cancer (Clinical) TNM Staging
description: AJCC 8th Edition (2017) clinical TNM staging for lip and oral cavity carcinoma, incorporating depth of invasion (DOI) for T classification.
inputs:
  - name: tumor_size_cm
    type: float
    description: Greatest dimension of the primary tumor in centimeters
  - name: depth_of_invasion_mm
    type: float
    description: Depth of invasion in millimeters (not tumor thickness); estimated clinically or radiographically
  - name: nodal_status
    type: string
    description: "Pattern of nodal involvement: none, ipsilateral_single, ipsilateral_multiple, contralateral, bilateral"
  - name: largest_node_cm
    type: float
    description: Size of the largest metastatic lymph node in centimeters
  - name: clinical_ene
    type: boolean
    description: Whether clinical extranodal extension is present (visible on exam or imaging)
  - name: adjacent_invasion
    type: boolean
    description: Whether tumor invades adjacent structures (cortical bone, inferior alveolar nerve, floor of mouth, skin of face)
  - name: advanced_invasion
    type: boolean
    description: Whether tumor invades masticator space, pterygoid plates, skull base, or encases carotid artery
  - name: distant_metastasis
    type: boolean
    description: Whether distant metastasis is present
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
  - name: stage_group
    type: string
    description: AJCC prognostic stage group
---

# Lip and Oral Cavity Cancer (Clinical) TNM Staging

## Description
Clinical TNM staging for carcinomas of the lip and oral cavity using the AJCC Cancer Staging Manual, 8th Edition (2017). This system applies to squamous cell carcinomas and other carcinomas arising from the mucosal surfaces of the lip (vermilion border and mucosa) and oral cavity (buccal mucosa, lower/upper alveolar ridge, retro-molar area, floor of mouth, hard palate, and anterior two-thirds of tongue).

A key change from the 7th edition is the incorporation of **depth of invasion (DOI)** into T classification. DOI is measured from the level of the basement membrane to the deepest point of tumor invasion and is **not** the same as tumor thickness.

## Clinical Use Case
Used to stage newly diagnosed lip and oral cavity carcinomas before definitive surgical or non-surgical treatment, based on clinical examination and imaging findings.

## Calculation Steps

### Step 1: Determine cT Category
| Category | Criteria |
|----------|----------|
| TX | Primary tumor cannot be assessed |
| Tis | Carcinoma in situ |
| T1 | Tumor ≤ 2 cm AND DOI ≤ 5 mm |
| T2 | Tumor ≤ 2 cm AND DOI > 5 mm, OR Tumor > 2 cm but ≤ 4 cm AND DOI ≤ 10 mm |
| T3 | Tumor > 2 cm but ≤ 4 cm AND DOI > 10 mm |
| T4a | Tumor > 4 cm, OR DOI > 10 mm, OR tumor invades adjacent structures (cortical bone, inferior alveolar nerve, floor of mouth, skin of face) |
| T4b | Tumor invades masticator space, pterygoid plates, skull base, or encases carotid artery |

**Note:** Superficial erosion of bone/tooth socket by a gingival primary alone is not sufficient for T4.

### Step 2: Determine cN Category
| Category | Criteria |
|----------|----------|
| NX | Regional lymph nodes cannot be assessed |
| N0 | No regional lymph node metastasis |
| N1 | Single ipsilateral node ≤ 3 cm without ENE |
| N2a | Single ipsilateral node > 3 cm but ≤ 6 cm without ENE |
| N2b | Multiple ipsilateral nodes, all ≤ 6 cm, without ENE |
| N2c | Bilateral or contralateral nodes, all ≤ 6 cm, without ENE |
| N3a | Any node > 6 cm without ENE |
| N3b | Any node(s) with clinical ENE |

### Step 3: Determine cM Category
| Category | Criteria |
|----------|----------|
| M0 | No distant metastasis |
| M1 | Distant metastasis present |

### Step 4: Assign Stage Group
| Stage | T | N | M |
|-------|---|---|---|
| I | T1 | N0 | M0 |
| II | T2 | N0 | M0 |
| III | T3 | N0 | M0 OR T1–T3 | N1 | M0 |
| IVA | T4a | N0–N1 | M0 OR T1–T4a | N2 | M0 |
| IVB | T4b | Any N | M0 OR Any T | N3 | M0 |
| IVC | Any T | Any N | M1 |

## Interpretation
- Early stage (I–II): Generally amenable to single-modality treatment (surgery or radiation).
- Stage III–IVA: Often require combined-modality therapy.
- Stage IVB–IVC: Associated with poor prognosis; treatment is often palliative or requires aggressive multimodal approaches.
- The presence of clinical ENE (N3b) upstages to at least Stage IVB regardless of T category.

## References
- Amin MB, Edge SB, Greene FL, et al., eds. AJCC Cancer Staging Manual. 8th ed. New York: Springer; 2017.
- Lydiatt WM, Patel SG, O'Sullivan B, et al. Head and Neck cancers—major changes in the American Joint Committee on Cancer eighth edition Cancer Staging Manual. CA Cancer J Clin. 2017;67(2):122-137.

## How to Run
bash
python "Lip and Oral Cavity Cancer (Clinical) TNM Staging/scripts/main.py" --patient_id <PATIENT_ID>
