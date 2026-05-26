---
name: Cervical Cancer TNM Staging
description: Classifies cervical cancer anatomically using the AJCC 8th edition (2017) TNM staging system based on primary tumor extent (T), regional lymph node involvement (N), and distant metastasis (M).
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to query EHR data for diagnosis, pathology, and imaging findings.
outputs:
  - name: T_stage
    type: string
    description: Primary tumor classification (e.g., T1a1, T1a2, T1b1, T1b2, T2a, T2b, T3a, T3b, T4)
  - name: N_stage
    type: string
    description: Regional lymph node classification (N0, N1)
  - name: M_stage
    type: string
    description: Distant metastasis classification (M0, M1)
  - name: FIGO_stage
    type: string
    description: Corresponding FIGO stage (IA1, IA2, IB1, IB2, IIA1, IIA2, IIB, IIIA, IIIB, IVA, IVB)
  - name: AJCC_stage_group
    type: string
    description: AJCC prognostic stage group
---

# Cervical Cancer TNM Staging

## Description
The TNM staging system anatomically classifies cervical malignancies based on the extent of the primary tumor, regional lymph node involvement, and distant metastases. This calculator uses the AJCC Cancer Staging Manual, 8th edition (2017), which aligns with the FIGO 2018 staging system.

## Clinical Use Case
This calculator is used when a patient has a confirmed diagnosis of invasive cervical carcinoma and the clinician needs to determine the anatomic extent of disease to guide treatment planning, including surgical approach, radiation field design, and eligibility for clinical trials.

## Calculation Steps

### Step 1: Determine T Stage (Primary Tumor)
- **TX**: Primary tumor cannot be assessed
- **T0**: No evidence of primary tumor
- **Tis**: Carcinoma in situ (preinvasive carcinoma)
- **T1 (FIGO I)**: Carcinoma confined to the cervix (extension to the corpus allowed)
  - **T1a (FIGO IA)**: Invasive carcinoma diagnosed only by microscopy
    - **T1a1 (FIGO IA1)**: Stromal invasion ≤3 mm in depth and ≤7 mm in horizontal spread
    - **T1a2 (FIGO IA2)**: Stromal invasion >3 mm but ≤5 mm in depth and ≤7 mm in horizontal spread
  - **T1b (FIGO IB)**: Clinically visible lesion or microscopic lesion >T1a2
    - **T1b1 (FIGO IB1)**: Clinically visible lesion ≤4 cm in greatest dimension
    - **T1b2 (FIGO IB2)**: Clinically visible lesion >4 cm in greatest dimension
- **T2 (FIGO II)**: Carcinoma invades beyond the uterus but not to the pelvic wall or lower third of vagina
  - **T2a (FIGO IIA)**: Without parametrial invasion
    - **T2a1 (FIGO IIA1)**: Clinically visible lesion ≤4 cm
    - **T2a2 (FIGO IIA2)**: Clinically visible lesion >4 cm
  - **T2b (FIGO IIB)**: With parametrial invasion
- **T3 (FIGO III)**: Tumor extends to pelvic wall and/or involves lower third of vagina and/or causes hydronephrosis or nonfunctioning kidney
  - **T3a (FIGO IIIA)**: Tumor involves lower third of vagina, no extension to pelvic wall
  - **T3b (FIGO IIIB)**: Tumor extends to pelvic wall and/or causes hydronephrosis or nonfunctioning kidney
- **T4 (FIGO IVA)**: Tumor invades mucosa of bladder or rectum and/or extends beyond true pelvis

### Step 2: Determine N Stage (Regional Lymph Nodes)
- **NX**: Regional lymph nodes cannot be assessed
- **N0**: No regional lymph node metastasis
- **N1**: Regional lymph node metastasis (FIGO IIIC: pelvic N1 = IIIC1, para-aortic N1 = IIIC2)

### Step 3: Determine M Stage (Distant Metastasis)
- **M0**: No distant metastasis
- **M1**: Distant metastasis (including peritoneal spread, lung, liver, supraclavicular nodes; FIGO IVB)

### Step 4: Assign Stage Group
| Stage | T | N | M |
|-------|---|---|---|
| IA1 | T1a1 | N0 | M0 |
| IA2 | T1a2 | N0 | M0 |
| IB1 | T1b1 | N0 | M0 |
| IB2 | T1b2 | N0 | M0 |
| IIA1 | T2a1 | N0 | M0 |
| IIA2 | T2a2 | N0 | M0 |
| IIB | T2b | N0 | M0 |
| IIIA | T3a | N0 | M0 |
| IIIB | T3b | N0 | M0 |
| IIIC1 | Any T | N1 (pelvic) | M0 |
| IIIC2 | Any T | N1 (para-aortic) | M0 |
| IVA | T4 | Any N | M0 |
| IVB | Any T | Any N | M1 |

## Interpretation
- **Stage IA1 (T1a1 N0 M0)**: Microinvasive disease with ≤3 mm invasion; may be managed with fertility-sparing cone excision or simple hysterectomy depending on margin status and LVSI.
- **Stage IA2 (T1a2 N0 M0)**: Microinvasive disease with 3–5 mm invasion; typically requires radical trachelectomy or radical hysterectomy with pelvic lymphadenectomy.
- **Stage IB–IIA**: Early-stage disease amendable to primary surgery or chemoradiation.
- **Stage IIB–IVA**: Locally advanced disease; definitive chemoradiation is standard of care.
- **Stage IVB**: Metastatic disease; systemic therapy with palliative intent.

## References
- American Joint Committee on Cancer (AJCC). AJCC Cancer Staging Manual. 8th edition. New York: Springer; 2017.
- Bhatla N, et al. Carcinoma of the cervix uteri: FIGO 2018 staging. Int J Gynaecol Obstet. 2018;143 Suppl 2:22-36.

## How to Run
bash
python "Cervical Cancer TNM Staging/scripts/main.py" --patient_id <PATIENT_ID>
