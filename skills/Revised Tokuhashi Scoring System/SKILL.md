---
name: Revised Tokuhashi Scoring System
description: Predicts survival prognosis in patients with spinal metastases to guide treatment decisions (conservative vs. palliative vs. excisional surgery).
inputs:
  - name: kps
    type: integer
    description: Karnofsky Performance Status score (0-100)
  - name: extraspinal_bone_mets
    type: integer
    description: Number of extraspinal bone metastases (outside the spine)
  - name: vertebral_body_mets
    type: integer
    description: Number of vertebral body metastases
  - name: major_organ_mets
    type: string
    description: Metastases to major internal organs - 'none', 'removable', or 'unremovable'
  - name: primary_site
    type: string
    description: Primary cancer site category - 'slow' (breast, thyroid, kidney, corpus uteri, rectum, myeloma, lymphoma), 'moderate' (liver, gallbladder, head/neck, prostate, melanoma, uterus), or 'fast' (lung, stomach, esophagus, bladder, pancreas, osteosarcoma, unknown)
  - name: frankel_grade
    type: string
    description: Frankel neurological grade - 'E' (no deficit), 'C_D' (moderate/mild palsy), or 'A_B' (complete/severe palsy)
outputs:
  - name: total_score
    type: integer
    description: Total Revised Tokuhashi score (0-15)
  - name: predicted_survival
    type: string
    description: Predicted survival category and treatment recommendation
---

# Revised Tokuhashi Scoring System

## Description
The Revised Tokuhashi Scoring System (2005) is a prognostic tool for patients with spinal metastases. It estimates expected survival to guide treatment decisions, particularly whether surgical intervention is warranted.

## Clinical Use Case
Used when a patient with spinal metastases is being evaluated for surgical vs. non-surgical management. The score helps determine whether the patient's expected survival justifies the morbidity of surgery.

## Calculation Steps

### Step 1: General Condition (Karnofsky Performance Status)
- Poor (KPS 0-40%): 0 points
- Moderate (KPS 50-70%): 1 point
- Good (KPS 80-100%): 2 points

### Step 2: Number of Extraspinal Bone Metastases
- ≥3: 0 points
- 1-2: 1 point
- 0: 2 points

### Step 3: Number of Vertebral Body Metastases
- ≥3: 0 points
- 2: 1 point
- 1: 2 points

### Step 4: Metastases to Major Internal Organs
- Unremovable: 0 points
- Removable: 1 point
- None: 2 points

### Step 5: Primary Site of Cancer
- Fast growth (lung, stomach, esophagus, bladder, pancreas, osteosarcoma, unknown): 0 points
- Moderate growth (liver, gallbladder, head/neck, prostate, melanoma, uterus): 1 point
- Slow growth (breast, thyroid, kidney, corpus uteri, rectum, multiple myeloma, lymphoma): 2 points

### Step 6: Severity of Spinal Cord Paralysis (Frankel Grade)
- Frankel A/B (complete/severe palsy): 0 points
- Frankel C/D (moderate/mild palsy): 1 point
- Frankel E (no palsy): 2 points

### Step 7: Total Score and Interpretation
- **0-8 points**: Expected survival <6 months; conservative/palliative treatment recommended
- **9-11 points**: Expected survival 6-12 months; intermediate zone - individualize treatment decision
- **12-15 points**: Expected survival ≥12 months; excisional surgery indicated

## Interpretation
The score stratifies patients into three prognostic groups. Patients scoring ≥12 are considered good surgical candidates with expected survival of at least 12 months. Those scoring ≤8 have limited life expectancy and are best served by palliative measures. The 9-11 range represents a gray zone where clinical judgment and patient preferences should guide decisions.

## References
- Tokuhashi Y, et al. A revised scoring system for preoperative evaluation of metastatic spine tumor prognosis. Spine. 2005;30(19):2186-2191.

## How to Run
bash
python "Revised Tokuhashi Scoring System/scripts/main.py" --patient_id <PATIENT_ID>
