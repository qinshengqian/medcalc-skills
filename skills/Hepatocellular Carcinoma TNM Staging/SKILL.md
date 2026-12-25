---
name: Hepatocellular Carcinoma TNM Staging
description: Stages hepatocellular carcinoma using the AJCC 8th edition (2017) TNM classification system based on tumor size (baseline/pre-treatment), number, vascular invasion, nodal involvement, and distant metastasis.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier
outputs:
  - name: T_category
    type: string
    description: Tumor category (T1a, T1b, T2, T3, T4)
  - name: N_category
    type: string
    description: Nodal category (N0, N1)
  - name: M_category
    type: string
    description: Metastasis category (M0, M1)
  - name: overall_stage
    type: string
    description: Overall stage grouping (Stage IA, IB, II, IIIA, IIIB, IVA, IVB)
---

# Hepatocellular Carcinoma TNM Staging

## Description
This calculator stages hepatocellular carcinoma (HCC) according to the AJCC 8th edition TNM classification system. It determines the anatomic extent of disease based on tumor characteristics (size, number, vascular invasion), regional lymph node involvement, and distant metastasis.

## Clinical Use Case
Used when a patient is diagnosed with hepatocellular carcinoma to determine the anatomic stage, which guides prognosis and treatment decisions. Essential for surgical planning, transplant eligibility assessment, and honest prognostic conversations with patients.

## Calculation Steps

### T Category (Primary Tumor)
- **T1a**: Solitary tumor ≤2 cm, with or without vascular invasion
- **T1b**: Solitary tumor >2 cm without vascular invasion
- **T2**: Solitary tumor >2 cm with vascular invasion, OR multiple tumors, none >5 cm
- **T3**: Multiple tumors, at least one >5 cm
- **T4**: Tumor(s) involving a major branch of the portal vein or hepatic vein, OR tumor(s) with direct invasion of adjacent organs other than the gallbladder, OR tumor(s) with perforation of visceral peritoneum

### N Category (Regional Lymph Nodes)
- **N0**: No regional lymph node metastasis
- **N1**: Regional lymph node metastasis

### M Category (Distant Metastasis)
- **M0**: No distant metastasis
- **M1**: Distant metastasis (includes non-regional lymph nodes, lung, bone, etc.)

### Stage Grouping (AJCC 8th Edition)
| Stage | T | N | M |
|-------|---|---|
| IA | T1a | N0 | M0 |
| IB | T1b | N0 | M0 |
| II | T2 | N0 | M0 |
| IIIA | T3 | N0 | M0 |
| IIIB | T4 | N0 | M0 |
| IVA | Any T | N1 | M0 |
| IVB | Any T | Any N | M1 |

## Interpretation
- **Stage IA**: Excellent prognosis; often amenable to surgical resection, ablation, or transplant
- **Stage IB**: Good prognosis; surgical resection, transplant (within Milan criteria), or locoregional therapy
- **Stage II**: Intermediate prognosis; may benefit from resection or locoregional therapy (TACE)
- **Stage IIIA**: Advanced local disease; multiple tumors with at least one >5 cm; locoregional or systemic therapy
- **Stage IIIB**: Locally advanced; major vascular invasion or adjacent organ involvement; systemic therapy or TACE
- **Stage IVA**: Advanced disease with regional nodal metastasis; systemic therapy recommended (e.g., atezolizumab + bevacizumab)
- **Stage IVB**: Metastatic disease with distant metastasis; systemic therapy is primary treatment; very poor prognosis

## How to Run
bash
python "Hepatocellular Carcinoma TNM Staging/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Amin MB, et al. AJCC Cancer Staging Manual, 8th edition. Springer, 2017.
- Bruix J, et al. Hepatocellular carcinoma: clinical practice guidelines. EASL. J Hepatol. 2018;69(1):182-236.