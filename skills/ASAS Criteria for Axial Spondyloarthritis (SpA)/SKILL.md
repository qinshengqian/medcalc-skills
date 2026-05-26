---
name: ASAS Criteria for Axial Spondyloarthritis (SpA)
description: Classifies axial spondyloarthritis according to Assessment of Spondyloarthritis International Society (ASAS) criteria.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: entry_criterion_met
    type: boolean
    description: Whether the entry criterion (back pain >=3 months and age at onset <45 years) is met
  - name: imaging_arm_met
    type: boolean
    description: Whether the imaging arm is satisfied (sacroiliitis on MRI/X-ray + >=1 SpA feature)
  - name: clinical_arm_met
    type: boolean
    description: Whether the clinical arm is satisfied (HLA-B27 positive + >=2 SpA features)
  - name: asas_criteria_met
    type: boolean
    description: Whether the patient meets ASAS classification criteria for axial SpA
  - name: spa_features_identified
    type: string
    description: List of SpA features identified from patient data
---

# ASAS Criteria for Axial Spondyloarthritis (SpA)

## Description
The ASAS classification criteria for axial spondyloarthritis (axSpA) were developed by the Assessment of Spondyloarthritis International Society to classify patients with chronic back pain as having axial SpA. The criteria include an entry criterion and two separate arms (imaging and clinical) for classification.

## Clinical Use Case
Used when evaluating a patient with chronic back pain (≥3 months duration) who is suspected of having axial spondyloarthritis. Particularly useful for patients with inflammatory back pain features, family history of SpA, or extra-articular manifestations.

## Calculation Steps

### Step 1: Entry Criterion
- Back pain ≥3 months duration AND age at onset <45 years
- If entry criterion not met → Not axial SpA by ASAS criteria

### Step 2: Imaging Arm
- Sacroiliitis on imaging (MRI showing active bone marrow edema/osteitis, or definite radiographic sacroiliitis per modified New York criteria)
- PLUS at least 1 SpA feature:
  - Inflammatory back pain
  - Arthritis
  - Enthesitis (heel)
  - Uveitis (anterior)
  - Dactylitis
  - Psoriasis
  - Crohn's disease/ulcerative colitis
  - Good response to NSAIDs
  - Family history of SpA
  - Elevated CRP
  - HLA-B27 positive

### Step 3: Clinical Arm
- HLA-B27 positive
- PLUS at least 2 other SpA features (from the list above)

### Step 4: Final Classification
- Entry criterion met AND (Imaging arm OR Clinical arm) → Classifies as axial SpA

## Interpretation
- **Meets criteria**: Patient can be classified as having axial spondyloarthritis per ASAS criteria
- **Does not meet criteria**: Patient does not fulfill ASAS classification criteria; however, this does not rule out clinical diagnosis
- A patient may meet criteria through both arms, one arm, or neither

## How to Run
bash
python "ASAS Criteria for Axial Spondyloarthritis (SpA)/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Rudwaleit M, et al. The development of Assessment of SpondyloArthritis international Society classification criteria for axial spondyloarthritis (part II): validation and final selection. Ann Rheum Dis. 2009;68(6):777-783.
2. Rudwaleit M, et al. The development of Assessment of SpondyloArthritis international Society classification criteria for axial spondyloarthritis (part I): classification of paper patients by expert opinion. Ann Rheum Dis. 2009;68(6):770-776.
