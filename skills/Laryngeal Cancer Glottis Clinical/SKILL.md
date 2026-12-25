---
name: Laryngeal Cancer Glottis (Clinical)
description: Classifies glottic laryngeal cancer clinically using the AJCC 8th edition (2017) TNM staging system based on primary tumor extent (T), regional lymph node involvement (N), and distant metastasis (M).
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to query EHR data for diagnosis, pathology, and imaging findings.
outputs:
  - name: T_stage
    type: string
    description: Primary tumor classification (Tis, T1a, T1b, T2, T3, T4a, T4b)
  - name: N_stage
    type: string
    description: Regional lymph node classification (N0, N1, N2a, N2b, N2c, N3a, N3b)
  - name: M_stage
    type: string
    description: Distant metastasis classification (M0, M1)
  - name: AJCC_stage_group
    type: string
    description: AJCC prognostic stage group (0, I, II, III, IVA, IVB, IVC)
---

# Laryngeal Cancer: Glottis (Clinical) TNM Staging

## Description
The TNM staging system anatomically classifies glottic laryngeal malignancies based on the extent of the primary tumor, regional lymph node involvement, and distant metastases. This calculator uses the AJCC Cancer Staging Manual, 8th edition (2017).

## Clinical Use Case
This calculator is used when a patient has a confirmed or suspected diagnosis of glottic laryngeal carcinoma and the clinician needs to determine the clinical anatomic extent of disease to guide treatment planning, including surgical approach (transoral vs open vs nonsurgical), radiation field design, and eligibility for clinical trials.

## Calculation Steps

### Step 1: Determine T Stage (Primary Tumor – Glottis)
- **TX**: Primary tumor cannot be assessed
- **T0**: No evidence of primary tumor
- **Tis**: Carcinoma in situ
- **T1**: Tumor limited to the vocal cord(s) (may involve anterior or posterior commissure) with normal mobility
  - **T1a**: Tumor limited to one vocal cord
  - **T1b**: Tumor involves both vocal cords
- **T2**: Tumor extends to supraglottis and/or subglottis, and/or with impaired vocal cord mobility
- **T3**: Tumor limited to the larynx with vocal cord fixation and/or invades any of the following: paraglottic space, inner cortex of the thyroid cartilage
- **T4a**: Moderately advanced local disease – Tumor invades through the outer cortex of the thyroid cartilage and/or invades tissues beyond the larynx (e.g., trachea, soft tissues of the neck including deep extrinsic muscle of the tongue, strap muscles, thyroid, or esophagus)
- **T4b**: Very advanced local disease – Tumor invades prevertebral space, encases carotid artery, or invades mediastinal structures

### Step 2: Determine N Stage (Regional Lymph Nodes)
- **NX**: Regional lymph nodes cannot be assessed
- **N0**: No regional lymph node metastasis
- **N1**: Metastasis in a single ipsilateral lymph node, ≤3 cm in greatest dimension, ENE negative
- **N2**: Metastasis as follows:
  - **N2a**: Metastasis in a single ipsilateral lymph node >3 cm but ≤6 cm, ENE negative
  - **N2b**: Metastasis in multiple ipsilateral lymph nodes ≤6 cm, ENE negative
  - **N2c**: Metastasis in bilateral or contralateral lymph nodes ≤6 cm, ENE negative
- **N3**: Metastasis as follows:
  - **N3a**: Metastasis in a lymph node >6 cm, ENE negative
  - **N3b**: Metastasis in any lymph node with clinically overt extranodal extension (ENE)

### Step 3: Determine M Stage (Distant Metastasis)
- **M0**: No distant metastasis
- **M1**: Distant metastasis

### Step 4: Assign Stage Group
| Stage | T | N | M |
|-------|---|---|---|
| 0 | Tis | N0 | M0 |
| I | T1 | N0 | M0 |
| II | T2 | N0 | M0 |
| III | T3 | N0 | M0 |
| III | T1-T3 | N1 | M0 |
| IVA | T4a | N0 | M0 |
| IVA | T4a | N1 | M0 |
| IVA | T1-T4a | N2 | M0 |
| IVB | T4b | Any N | M0 |
| IVB | Any T | N3 | M0 |
| IVC | Any T | Any N | M1 |

## Interpretation
- **Stage 0 (Tis N0 M0)**: Carcinoma in situ; managed with local measures (laser, radiation).
- **Stage I (T1 N0 M0)**: Early glottic cancer limited to vocal cord(s) with normal mobility; excellent prognosis; options include transoral laser microsurgery, radiation, or transoral robotic surgery.
- **Stage II (T2 N0 M0)**: Tumor extends to supraglottis/subglottis or impairs cord mobility; single-modality treatment (radiation or surgery) still feasible.
- **Stage III (T3 N0 M0 or T1-T3 N1 M0)**: Locally advanced; typically requires combined-modality therapy (surgery + adjuvant radiation or concurrent chemoradiation).
- **Stage IVA (T4a N0-N1 M0 or T1-T4a N2 M0)**: Moderately advanced; requires multimodality treatment. Surgical options include total laryngectomy with neck dissection followed by adjuvant therapy, or organ-preservation chemoradiation.
- **Stage IVB (T4b Any N M0 or Any T N3 M0)**: Very advanced; typically nonsurgical management with chemoradiation or systemic therapy.
- **Stage IVC (Any T Any N M1)**: Metastatic disease; systemic therapy with palliative intent.

## References
- American Joint Committee on Cancer (AJCC). AJCC Cancer Staging Manual. 8th edition. New York: Springer; 2017.
- Lydiatt WM, et al. Larynx. In: Amin MB, Edge SB, eds. AJCC Cancer Staging Manual. 8th ed. Springer; 2017:73-82.

## How to Run
bash
python "Laryngeal Cancer Glottis Clinical/scripts/main.py" --patient_id <PATIENT_ID>