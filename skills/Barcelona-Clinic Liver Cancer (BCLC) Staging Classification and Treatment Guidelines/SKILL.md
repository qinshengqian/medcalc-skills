---
name: Barcelona-Clinic Liver Cancer (BCLC) Staging Classification and Treatment Guidelines
description: Integrates tumor extent, liver function (Child-Pugh), and performance status (ECOG) to classify HCC into prognostic stages and recommend treatment pathways
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR database
outputs:
  - name: bclc_stage
    type: string
    description: BCLC stage (0, A, B, C, or D)
  - name: bclc_stage_name
    type: string
    description: Full name of BCLC stage (Very Early, Early, Intermediate, Advanced, Terminal)
  - name: child_pugh_class
    type: string
    description: Child-Pugh class (A, B, or C)
  - name: child_pugh_score
    type: integer
    description: Child-Pugh score (5-15)
  - name: ecog_ps
    type: integer
    description: ECOG performance status (0-4)
  - name: tumor_characteristics
    type: string
    description: Summary of tumor extent (size, number, vascular invasion, extrahepatic spread)
  - name: treatment_recommendation
    type: string
    description: Recommended treatment pathway based on BCLC stage
---

# Barcelona-Clinic Liver Cancer (BCLC) Staging Classification and Treatment Guidelines

## Description
The BCLC staging system is the most widely used prognostic classification for hepatocellular carcinoma (HCC). It integrates three key domains:
1. **Tumor extent**: Number and size of lesions, presence of macrovascular invasion, and extrahepatic spread
2. **Liver function**: Assessed by Child-Pugh classification (incorporating bilirubin, albumin, INR, ascites, encephalopathy)
3. **Performance status**: ECOG Performance Status scale

## Clinical Use Case
The BCLC system is used at initial HCC diagnosis to:
- Classify patients into prognostic stages
- Guide first-line treatment recommendations
- Facilitate honest prognostic discussions with patients

## Calculation Steps

### Step 1: Calculate Child-Pugh Score
| Parameter | 1 Point | 2 Points | 3 Points |
|-----------|---------|----------|----------|
| Bilirubin (mg/dL) | <2.0 | 2.0-3.0 | >3.0 |
| Albumin (g/dL) | >3.5 | 2.8-3.5 | <2.8 |
| INR | <1.7 | 1.7-2.3 | >2.3 |
| Ascites | Absent | Mild | Moderate/Severe |
| Encephalopathy | Absent | Grade I-II | Grade III-IV |

Child-Pugh A = 5-6 points; B = 7-9 points; C = 10-15 points

### Step 2: Determine Tumor Extent
- Number of tumors (single vs. 2-3 vs. ≥4)
- Size of largest tumor (≤2cm vs >2cm vs >3cm)
- Macrovascular invasion (portal/hepatic vein involvement)
- Extrahepatic spread (nodal or distant metastases)

### Step 3: Assess ECOG Performance Status
- 0: Fully active
- 1: Restricted but ambulatory
- 2: Ambulatory, unable to work
- 3-4: Bedridden

### Step 4: Assign BCLC Stage
| BCLC Stage | Tumor | Child-Pugh | ECOG | Treatment |
|------------|-------|------------|------|----------|
| 0 (Very Early) | Single ≤2cm | A | 0 | Resection / Transplant / Ablation |
| A (Early) | Single >2cm or 2-3 tumors all ≤3cm | A-B | 0-1 | Resection / Transplant / Ablation |
| B (Intermediate) | Multinodular (>3 nodules or any >3cm), no vascular invasion | A-B | 0-1 | TACE |
| C (Advanced) | Vascular invasion and/or extrahepatic spread | A-B | 1-2 | Systemic therapy |
| D (Terminal) | Any | C | 3-4 | Best supportive care |

## Interpretation
- **BCLC 0**: Excellent prognosis; curative options available
- **BCLC A**: Good prognosis; curative options (resection, transplant per Milan criteria, ablation)
- **BCLC B**: Intermediate prognosis; TACE is first-line; consider transplant if downstaged
- **BCLC C**: Poor prognosis; systemic therapy (atezolizumab + bevacizumab first-line)
- **BCLC D**: Very poor prognosis; focus on symptom management and quality of life

## How to Run
bash
python Barcelona-Clinic Liver Cancer (BCLC) Staging Classification and Treatment Guidelines/scripts/main.py --patient_id <PATIENT_ID>


## References
1. Llovet JM, et al. Design of Endpoints and Clinical Trials in Hepatocellular Carcinoma. J Hepatol. 2022.
2. EASL Clinical Practice Guidelines: Management of Hepatocellular Carcinoma. J Hepatol. 2018.
3. Marrero JA, et al. Diagnosis, Staging, and Management of Hepatocellular Carcinoma: 2018 Practice Guidance by the AASLD. Hepatology. 2018.
4. Reig M, et al. BCLC strategy for prognosis prediction and treatment recommendation: The 2022 update. J Hepatol. 2022.