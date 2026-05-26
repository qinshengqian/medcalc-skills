---
name: FIGO Staging for Ovarian Cancer (2014)
description: Determines the FIGO 2014 stage for ovarian cancer based on surgical, pathologic, and imaging findings including tumor laterality, capsule integrity, surface involvement, ascites/washings cytology, pelvic extension, peritoneal spread, lymph node involvement, and distant metastasis.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier used to query EHR data for staging-relevant clinical, imaging, surgical, and pathologic findings.
outputs:
  - name: figo_stage
    type: string
    description: The FIGO 2014 stage (e.g., IA, IC1, IIIA1, IIIC, IVB)
  - name: staging_reasoning
    type: string
    description: Detailed explanation of why the assigned stage was chosen based on available findings
  - name: staging_basis
    type: string
    description: Whether staging is based on clinical/imaging findings alone or surgical/pathologic confirmation
  - name: additional_findings_needed
    type: string
    description: List of findings that would be needed to confirm or refine the stage
---

# FIGO Staging for Ovarian Cancer (2014)

## Description
The FIGO 2014 staging system for ovarian, fallopian tube, and primary peritoneal cancer classifies disease extent based on surgical and pathologic findings. It ranges from Stage I (confined to ovaries) through Stage IV (distant metastasis), with substages reflecting specific patterns of spread.

## Clinical Use Case
This staging system is used after a diagnosis of ovarian cancer (or when a suspicious adnexal mass is being evaluated for surgical management) to:
- Determine the anatomic extent of disease
- Guide surgical planning and the extent of staging procedures
- Inform adjuvant therapy decisions (chemotherapy, radiation)
- Provide prognostic information
- Enable standardized communication between providers

## Calculation Steps

### Step 1: Gather Clinical and Imaging Data
- Laterality of ovarian involvement (unilateral vs bilateral)
- Capsule integrity (intact vs ruptured)
- Tumor on ovarian surface (present vs absent)
- Ascites (present vs absent) and cytology results
- Peritoneal washings cytology
- Pelvic extension (uterus, fallopian tubes, other pelvic structures)
- Peritoneal involvement beyond pelvis
- Lymph node status (pelvic and para-aortic)
- Distant metastasis (pleural effusion cytology, parenchymal organ mets)

### Step 2: Apply FIGO 2014 Criteria

**Stage I** – Tumor confined to ovaries:
- **IA**: One ovary, capsule intact, no surface tumor, negative washings/ascites
- **IB**: Both ovaries, capsules intact, no surface tumor, negative washings/ascites
- **IC1**: Surgical spill intraoperatively
- **IC2**: Capsule ruptured before surgery OR tumor on ovarian surface
- **IC3**: Malignant cells in ascites or peritoneal washings

**Stage II** – Tumor involving one or both ovaries with pelvic extension (below pelvic brim):
- **IIA**: Extension/implants on uterus and/or fallopian tube(s)
- **IIB**: Extension to other pelvic intraperitoneal tissues

**Stage III** – Tumor involving one or both ovaries with peritoneal spread beyond pelvis and/or retroperitoneal lymph node metastasis:
- **IIIA1**: Positive retroperitoneal lymph nodes only
  - IIIA1(i): Nodal metastasis ≤10 mm
  - IIIA1(ii): Nodal metastasis >10 mm
- **IIIA2**: Microscopic extrapelvic peritoneal involvement ± positive nodes
- **IIIB**: Macroscopic extrapelvic peritoneal metastasis ≤2 cm ± positive nodes
- **IIIC**: Macroscopic extrapelvic peritoneal metastasis >2 cm ± positive nodes (includes liver/spleen capsule extension)

**Stage IV** – Distant metastasis beyond peritoneal cavity:
- **IVA**: Pleural effusion with positive cytology
- **IVB**: Parenchymal organ metastases, extra-abdominal lymph nodes, inguinal lymph nodes

### Step 3: Determine Staging Basis
- **Clinical/Imaging**: Based on preoperative imaging and examination only
- **Surgical/Pathologic**: Based on operative findings and pathology confirmation

### Step 4: Identify Additional Findings Needed
- List any findings that are unknown but would affect staging
- Specify which surgical staging procedures are needed

## Interpretation
- **Stage I**: Disease confined to ovaries; generally favorable prognosis; early-stage management
- **Stage II**: Pelvic extension; requires comprehensive surgical staging
- **Stage III**: Most common presentation; peritoneal spread or nodal disease; typically requires debulking surgery + chemotherapy
- **Stage IV**: Distant disease; systemic treatment approach; poorest prognosis

## References
1. Prat J, FIGO Committee on Gynecologic Oncology. Staging classification for cancer of the ovary, fallopian tube, and peritoneum. Int J Gynaecol Obstet. 2014;124(1):1-5.
2. Mutch DG, Prat J. 2014 FIGO staging for ovarian, fallopian tube and peritoneal cancer. Gynecol Oncol. 2014;133(3):401-404.

## How to Run

python "FIGO Staging for Ovarian Cancer (2014)/scripts/main.py" --patient_id <PATIENT_ID>
