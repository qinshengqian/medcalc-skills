---
name: Major Salivary Gland Cancer (Clinical)
description: AJCC 8th Edition clinical TNM staging for major salivary gland cancers (parotid, submandibular, sublingual)
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR database
outputs:
  - name: cT
    type: string
    description: Clinical T category (cT1, cT2, cT3, cT4a, cT4b)
  - name: cN
    type: string
    description: Clinical N category (cN0, cN1, cN2a, cN2b, cN2c, cN3)
  - name: cM
    type: string
    description: Clinical M category (cM0, cM1)
  - name: clinical_stage
    type: string
    description: Overall clinical stage group
---

# Major Salivary Gland Cancer (Clinical)

## Description
This calculator determines the clinical TNM (cTNM) stage for major salivary gland cancers (parotid, submandibular, and sublingual glands) according to the AJCC Cancer Staging Manual, 8th Edition (2017). Clinical staging is based on imaging and physical examination findings obtained prior to any definitive surgical treatment.

## Clinical Use Case
Used when a patient presents with a suspected or biopsy-proven malignancy of a major salivary gland and the clinician needs to assign a clinical TNM stage to guide treatment planning, determine resectability, and assess prognosis.

## Calculation Steps

### Clinical T Category (cT)
- **cT1**: Tumor ≤2 cm in greatest dimension without extraparenchymal extension*
- **cT2**: Tumor >2 cm but ≤4 cm in greatest dimension without extraparenchymal extension*
- **cT3**: Tumor >4 cm and/or tumor having extraparenchymal extension*
- **cT4a**: Tumor invades skin, mandible, ear canal, and/or facial nerve
- **cT4b**: Tumor invades skull base and/or pterygoid plates and/or encases carotid artery

*Extraparenchymal extension is clinical or macroscopic evidence of invasion of soft tissues. Microscopic evidence alone does not constitute extraparenchymal extension for classification purposes.

**Key criterion for unresectability**: Encasement of the carotid artery greater than 270 degrees qualifies as cT4b and generally indicates surgically unresectable disease.

### Clinical N Category (cN)
AJCC 8th edition uses ENE (extranodal extension) for N classification:
- **cN0**: No regional lymph node metastasis
- **cN1**: Metastasis in a single ipsilateral lymph node, ≤3 cm in greatest dimension, ENE(−)
- **cN2a**: Metastasis in a single ipsilateral lymph node, >3 cm but ≤6 cm in greatest dimension, ENE(−); OR a single ipsilateral lymph node ≤3 cm with clinically overt ENE(+)
- **cN2b**: Metastasis in multiple ipsilateral lymph nodes, none >6 cm in greatest dimension, ENE(−)
- **cN2c**: Metastasis in bilateral or contralateral lymph nodes, none >6 cm in greatest dimension, ENE(−)
- **cN3a**: Metastasis in a lymph node >6 cm in greatest dimension, ENE(−)
- **cN3b**: Metastasis in any lymph node with clinically overt ENE(+)

### Clinical M Category (cM)
- **cM0**: No distant metastasis
- **cM1**: Distant metastasis present

### Stage Grouping
| Stage | T | N | M |
|-------|---|---|---|
| I | T1 | N0 | M0 |
| II | T2 | N0 | M0 |
| III | T3 | N0 | M0 |
| IVA | T1-T3 | N1 | M0 |
| IVA | T4a | N0-N1 | M0 |
| IVB | T4b | Any N | M0 |
| IVB | Any T | N2-N3 | M0 |
| IVC | Any T | Any N | M1 |

Note: N2 includes N2a, N2b, N2c; N3 includes N3a and N3b.

## Interpretation
- **cT4b** indicates tumor encasement of the carotid artery (>270°), invasion of the skull base, or pterygoid plates — this typically renders the tumor surgically unresectable and mandates non-surgical management (definitive chemoradiation).
- **cN2b** indicates multiple ipsilateral lymph node metastases, which upstages to at least Stage IVB when combined with T4b.
- **Stage IVB** disease is advanced and generally treated with non-surgical approaches (chemoradiation or induction chemotherapy followed by chemoradiation).

## References
- American Joint Committee on Cancer (AJCC). AJCC Cancer Staging Manual. 8th edition. New York: Springer; 2017.
- Amin MB, Edge SB, Greene FL, et al., eds. AJCC Cancer Staging Manual. 8th ed. New York, NY: Springer; 2017.

## How to Run
bash
python "Major Salivary Gland Cancer (Clinical)/scripts/main.py" --patient_id <PATIENT_ID>
