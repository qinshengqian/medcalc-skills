---
name: Modified Response Evaluation Criteria in Solid Tumors (mRECIST)
description: Assesses tumor response in hepatocellular carcinoma (HCC) based on changes in viable (arterially enhancing) tumor tissue on contrast-enhanced imaging.
inputs:
  - name: baseline_viable_diameters
    type: string
    description: Comma-separated list of longest diameters (mm) of viable (arterially enhancing) target lesions at baseline
  - name: followup_viable_diameters
    type: string
    description: Comma-separated list of longest diameters (mm) of viable (arterially enhancing) target lesions at follow-up
  - name: new_lesions
    type: boolean
    description: Whether new lesions have appeared at follow-up
  - name: non_target_complete_response
    type: boolean
    description: Whether all non-target lesions have disappeared (complete response of non-target disease)
outputs:
  - name: baseline_sum
    type: float
    description: Sum of baseline viable target lesion diameters (mm)
  - name: followup_sum
    type: float
    description: Sum of follow-up viable target lesion diameters (mm)
  - name: percent_change
    type: float
    description: Percentage change in sum of viable diameters from baseline to follow-up
  - name: target_lesion_response
    type: string
    description: Response category for target lesions (CR, PR, SD, PD)
  - name: overall_response
    type: string
    description: Overall mRECIST response category (CR, PR, SD, PD)
---

# Modified Response Evaluation Criteria in Solid Tumors (mRECIST) for HCC

## Description
mRECIST is a modification of the RECIST 1.1 criteria specifically adapted for hepatocellular carcinoma (HCC). Unlike conventional RECIST which measures total tumor size (including necrotic tissue), mRECIST assesses only the viable (arterially enhancing) portion of the tumor on contrast-enhanced imaging. This is critical for HCC because treatments like TACE, sorafenib, and other locoregional therapies often cause tumor necrosis without significant shrinkage of the overall lesion.

## Clinical Use Case
Used to evaluate tumor response after locoregional therapy (TACE, TARE, ablation) or systemic therapy for HCC. Essential for:
- Determining adequacy of bridging therapy while on transplant waitlist
- Deciding whether additional treatment cycles are needed
- Assessing disease control for transplant eligibility maintenance
- Evaluating response in clinical trials

## Calculation Steps

### 1. Identify Target Lesions
- Select up to 2 measurable lesions per organ and 5 total target lesions
- A measurable lesion in HCC is one with viable (arterially enhancing) tissue ≥10 mm on contrast-enhanced CT/MRI

### 2. Measure Viable Tumor
- Measure the longest diameter of the viable (arterially enhancing) component only
- Do NOT include necrotic/non-enhancing portions in the measurement

### 3. Calculate Sum of Diameters
- Sum the longest viable diameters of all target lesions
- Baseline sum and follow-up sum are recorded

### 4. Determine Target Lesion Response
- **Complete Response (CR)**: Disappearance of all intratumoral arterial enhancement in all target lesions
- **Partial Response (PR)**: At least 30% decrease in the sum of diameters of viable (enhancing) target lesions, referenced to baseline sum
- **Stable Disease (SD)**: Neither sufficient shrinkage to qualify as PR nor sufficient increase to qualify as PD
- **Progressive Disease (PD)**: At least 20% increase in the sum of diameters of viable target lesions, referenced to the smallest sum observed (nadir), AND an absolute increase of at least 5 mm

### 5. Assess Non-Target Lesions
- **CR**: Disappearance of all non-target lesions
- **Non-CR/Non-PD**: Persistence of one or more non-target lesions
- **PD**: Unequivocal progression of existing non-target lesions

### 6. Assess for New Lesions
- Appearance of new arterial enhancing lesions = PD

### 7. Determine Overall Response
- Worst response across target, non-target, and new lesion assessments

## Interpretation
- **CR**: Best possible response; no viable tumor visible; may support transplant listing without further bridging
- **PR**: Significant tumor reduction; treatment effective; continue current strategy
- **SD**: Tumor controlled but not regressing; consider additional treatment if on transplant waitlist
- **PD**: Tumor progressing; may need change in treatment strategy; transplant listing may be jeopardized

## References
- Lencioni R, Llovet JM. Modified RECIST (mRECIST) assessment for hepatocellular carcinoma. Semin Liver Dis. 2010;30(1):52-60.
- Eisenhauer EA, et al. New response evaluation criteria in solid tumours: Revised RECIST guideline (version 1.1). Eur J Cancer. 2009;45(2):228-247.

## How to Run
bash
python "Modified Response Evaluation Criteria in Solid Tumors (mRECIST)/scripts/main.py" --patient_id <PATIENT_ID>
