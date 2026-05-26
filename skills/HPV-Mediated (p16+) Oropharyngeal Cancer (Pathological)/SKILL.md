---
name: HPV-Mediated (p16+) Oropharyngeal Cancer (Pathological)
description: Pathological TNM staging for HPV-mediated (p16-positive) oropharyngeal squamous cell carcinoma per AJCC 8th edition (2017)
inputs:
  - name: patient_id
    type: string
    description: Patient identifier used to retrieve EHR data
outputs:
  - name: p16_status
    type: string
    description: p16 immunohistochemistry result (Positive, Negative, Not tested)
  - name: hpv_status
    type: string
    description: HPV testing result (Positive, Negative, Not tested)
  - name: oropharyngeal_eligible
    type: boolean
    description: Whether the primary site is eligible for HPV+ oropharyngeal staging per AJCC 8th edition
  - name: pT_category
    type: string
    description: Pathological T category (pT1, pT2, pT3, pT4)
  - name: pN_category
    type: string
    description: Pathological N category (pN0, pN1, pN2a, pN2b, pN2c, pN3a, pN3b)
  - name: M_category
    type: string
    description: Distant metastasis category (M0, M1)
  - name: stage_group
    type: string
    description: Overall pathological stage group (I, II, III, IV)
  - name: caveat
    type: string
    description: Important caveat if primary site is not oropharyngeal (null if oropharyngeal)
---

# HPV-Mediated (p16+) Oropharyngeal Cancer (Pathological)

## Description
This calculator determines the pathological TNM stage for HPV-mediated (p16-positive) oropharyngeal squamous cell carcinoma using the AJCC 8th edition (2017) staging system. Pathological staging applies to patients who have undergone surgical resection and have histopathological specimen data available.

## Clinical Use Case
Used after surgical resection (e.g., tonsillectomy, neck dissection) to assign pathological T and N categories based on actual specimen measurements and histologic findings. This staging system is specific to p16-positive/HPV-mediated oropharyngeal cancers, which carry a significantly better prognosis than HPV-negative tumors and therefore use a separate, more favorable staging algorithm.

## Calculation Steps

### Step 1: Confirm Eligibility
- Verify p16 positivity by immunohistochemistry (diffuse nuclear and cytoplasmic staining in ≥70% of tumor cells) or HPV positivity by ISH/PCR
- Confirm primary site is oropharynx (tonsil, base of tongue, soft palate, posterior pharyngeal wall)

### Step 2: Determine Pathological T Category (pT)
- **pT1**: Tumor ≤2 cm in greatest dimension
- **pT2**: Tumor >2 cm but ≤4 cm in greatest dimension
- **pT3**: Tumor >4 cm in greatest dimension OR extension to lingual surface of epiglottis
- **pT4**: Tumor invades larynx, extrinsic muscles of tongue, medial pterygoid, hard palate, mandible, or beyond

*Mucosal extension to lingual surface of epiglottis from primary tumors of the base of tongue and vallecula does not constitute invasion of the larynx (classified as pT3, not pT4).*

### Step 3: Determine Pathological N Category (pN)
- **pN0**: No regional lymph node metastasis
- **pN1**: Metastasis to 1 ipsilateral lymph node, ≤3 cm in greatest dimension, ENE-negative
- **pN2a**: Metastasis to 1 ipsilateral lymph node ≤3 cm with ENE-positive, OR 1 ipsilateral lymph node >3 cm but ≤6 cm, ENE-negative
- **pN2b**: Multiple ipsilateral lymph node metastases, none >6 cm, ENE-negative
- **pN2c**: Bilateral or contralateral lymph node metastases, none >6 cm, ENE-negative
- **pN3a**: Metastasis in a lymph node >6 cm, ENE-negative
- **pN3b**: Metastasis in any lymph node(s) with clinically overt extranodal extension (ENE-positive)

*ENE = Extranodal extension. ENE-negative means no extranodal spread; ENE-positive means histologic evidence of extranodal spread.*

### Step 4: Determine M Category
- **M0**: No distant metastasis
- **M1**: Distant metastasis present

### Step 5: Assign Pathological Stage Group

| Stage | pT | pN | M |
|-------|----|----|---|
| I | pT1–pT2 | pN0–pN1 | M0 |
| II | pT1–pT2 | pN2 | M0 |
| II | pT3 | pN0–pN1 | M0 |
| III | pT1–pT2 | pN3 | M0 |
| III | pT3 | pN2–pN3 | M0 |
| III | pT4 | Any pN | M0 |
| IV | Any pT | Any pN | M1 |

## Interpretation
- **Stage I**: Excellent prognosis; may be candidate for treatment de-intensification protocols
- **Stage II**: Favorable prognosis but higher risk than Stage I; standard combined modality therapy typically recommended
- **Stage III**: Higher risk category; full-dose combined modality therapy warranted
- **Stage IV**: Distant metastatic disease; systemic therapy focus

HPV-mediated oropharyngeal cancers have substantially better outcomes than HPV-negative counterparts at each stage. Stage I disease in particular has >85% 3-year overall survival, supporting de-intensification strategies.

## References
1. American Joint Committee on Cancer (AJCC). AJCC Cancer Staging Manual. 8th edition. New York: Springer; 2017.
2. Lydiatt WM, Patel SG, O'Sullivan B, et al. Head and Neck cancers—major changes in the American Joint Committee on cancer eighth edition cancer staging manual. CA Cancer J Clin. 2017;67(2):122-137.
3. Huang SH, Xu W, Waldron J, et al. Refining American Joint Committee on Cancer/Union for International Cancer Control TNM stage and prognostic groups for Human Papillomavirus-related oropharyngeal carcinomas. J Clin Oncol. 2015;33(8):836-845.

## How to Run
bash
python "HPV-Mediated (p16+) Oropharyngeal Cancer (Pathological)/scripts/main.py" --patient_id <PATIENT_ID>

