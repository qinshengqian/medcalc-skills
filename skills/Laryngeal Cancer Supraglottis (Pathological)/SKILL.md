---
name: Laryngeal Cancer: Supraglottis (Pathological)
description: Classifies supraglottic laryngeal cancer pathologically using the AJCC 8th edition (2017) TNM staging system based on pathological primary tumor extent (pT), pathological regional lymph node involvement (pN), and distant metastasis (M).
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to query EHR data for surgical pathology, diagnostic, and imaging findings.
outputs:
  - name: pT_stage
    type: string
    description: Pathological primary tumor classification (pT0, pTis, pT1, pT2, pT3, pT4a, pT4b, pTX)
  - name: pN_stage
    type: string
    description: Pathological regional lymph node classification (pN0, pN1, pN2a, pN2b, pN2c, pN3a, pN3b, pNX)
  - name: pM_stage
    type: string
    description: Distant metastasis classification (cM0, cM1)
  - name: AJCC_stage_group
    type: string
    description: Overall pathological stage group (0, I, II, III, IVA, IVB, IVC)
---

# Laryngeal Cancer: Supraglottis (Pathological) TNM Staging

## Description
The pathological TNM staging system anatomically classifies supraglottic laryngeal malignancies based on the pathological extent of the primary tumor (after surgical resection), pathological regional lymph node involvement, and distant metastases. This calculator uses the AJCC Cancer Staging Manual, 8th edition (2017).

## Clinical Use Case
This calculator is used when a patient has undergone surgical resection of a supraglottic laryngeal carcinoma and the clinician needs to determine the pathological anatomic extent of disease to guide adjuvant treatment decisions (radiation, chemoradiation), assess prognosis, and determine eligibility for clinical trials.

## Calculation Steps

### Step 1: Determine pT Stage (Pathological Primary Tumor – Supraglottis)
- **pTX**: Primary tumor cannot be assessed pathologically
- **pT0**: No evidence of primary tumor (no supraglottic resection performed, or resection shows no tumor)
- **pTis**: Carcinoma in situ
- **pT1**: Tumor limited to one subsite of supraglottis with normal vocal cord mobility
- **pT2**: Tumor invades mucosa of more than one adjacent subsite of supraglottis or glottis or region outside the supraglottis (e.g., mucosa of base of tongue, vallecula, medial wall of pyriform sinus) without fixation of the larynx
- **pT3**: Tumor limited to larynx with vocal cord fixation and/or invades any of the following: postcricoid area, pre-epiglottic space, paraglottic space, and/or inner cortex of thyroid cartilage
- **pT4a**: Moderately advanced local disease – Tumor invades through the thyroid cartilage and/or invades tissues beyond the larynx (e.g., trachea, soft tissues of the neck including deep extrinsic muscle of the tongue, strap muscles, thyroid, or esophagus)
- **pT4b**: Very advanced local disease – Tumor invades prevertebral space, encases carotid artery, or invades mediastinal structures

**Supraglottic subsites**: Suprahyoid epiglottis, infrahyoid epiglottis, aryepiglottic folds (laryngeal aspect), ventricular bands (false cords), ventricular cavities

### Step 2: Determine pN Stage (Pathological Regional Lymph Nodes)
- **pNX**: Regional lymph nodes cannot be assessed pathologically
- **pN0**: No regional lymph node metastasis on pathology
- **pN1**: Metastasis in a single ipsilateral lymph node, ≤3 cm in greatest dimension, ENE negative
- **pN2**:
  - **pN2a**: Metastasis in a single ipsilateral lymph node >3 cm but ≤6 cm, ENE negative
  - **pN2b**: Metastasis in multiple ipsilateral lymph nodes ≤6 cm, ENE negative
  - **pN2c**: Metastasis in bilateral or contralateral lymph nodes ≤6 cm, ENE negative
- **pN3**:
  - **pN3a**: Metastasis in a lymph node >6 cm, ENE negative
  - **pN3b**: Metastasis in any lymph node with clinically overt extranodal extension (ENE positive)

### Step 3: Determine M Stage (Distant Metastasis)
- **cM0**: No distant metastasis
- **cM1**: Distant metastasis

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

Note: pT0 (no primary tumor identified at supraglottis on pathology) does not fit standard stage group categories. When pT0 is assigned because no supraglottic resection was performed or because pathology confirmed no supraglottic primary, the stage group should reflect that the supraglottis is not the primary disease site.

## Interpretation
- **Stage 0 (pTis pN0 cM0)**: Carcinoma in situ; managed with local measures; excellent prognosis.
- **Stage I (pT1 pN0 cM0)**: Early supraglottic cancer limited to one subsite; options include transoral laser microsurgery, radiation, or supraglottic laryngectomy.
- **Stage II (pT2 pN0 cM0)**: Tumor involves more than one subsite or adjacent region without fixation; single-modality treatment still feasible.
- **Stage III (pT3 pN0 cM0 or pT1-pT3 pN1 cM0)**: Locally advanced; typically requires combined-modality therapy.
- **Stage IVA (pT4a pN0-pN1 cM0 or pT1-pT4a pN2 cM0)**: Moderately advanced; requires multimodality treatment.
- **Stage IVB (pT4b Any N cM0 or Any T pN3 cM0)**: Very advanced; typically nonsurgical management.
- **Stage IVC (Any T Any N cM1)**: Metastatic disease; systemic therapy with palliative intent.
- **pT0**: No pathological evidence of a supraglottic primary; stage group not applicable if primary site is elsewhere.

## References
- American Joint Committee on Cancer (AJCC). AJCC Cancer Staging Manual. 8th edition. New York: Springer; 2017.
- Lydiatt WM, et al. Larynx. In: Amin MB, Edge SB, eds. AJCC Cancer Staging Manual. 8th ed. Springer; 2017:73-82.

## How to Run
bash
python "Laryngeal Cancer Supraglottis (Pathological)/scripts/main.py" --patient_id <PATIENT_ID>