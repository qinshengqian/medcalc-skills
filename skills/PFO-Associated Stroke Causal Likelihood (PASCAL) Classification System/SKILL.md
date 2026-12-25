---
name: PFO-Associated Stroke Causal Likelihood (PASCAL) Classification System
description: Assesses stroke causality due to patent foramen ovale (PFO) by combining RoPE Score and high-risk PFO features (large shunt size and/or atrial septal aneurysm).
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: rope_score
    type: integer
    description: The Risk of Paradoxical Embolism (RoPE) score (0-10)
  - name: rope_ge_7
    type: boolean
    description: Whether the RoPE score is >= 7
  - name: high_risk_pfo
    type: boolean
    description: Whether high-risk PFO features are present (large shunt and/or atrial septal aneurysm)
  - name: pascal_classification
    type: string
    description: PASCAL classification - Probable, Possible, or Unlikely
---

# PFO-Associated Stroke Causal Likelihood (PASCAL) Classification System

## Description
The PASCAL Classification System assesses the likelihood that a patent foramen ovale (PFO) is causally related to an index ischemic stroke. It combines the Risk of Paradoxical Embolism (RoPE) score with PFO-specific high-risk anatomical features to stratify patients into three categories of causal relatedness.

## Clinical Use Case
This calculator is used in patients with an ischemic stroke who are found to have a PFO on echocardiography. It helps determine whether the PFO is a likely contributor to the stroke or likely an incidental finding. This distinction is critical for deciding whether PFO closure may be beneficial for secondary stroke prevention.

## Calculation Steps

### Step 1: Calculate the RoPE Score
The RoPE (Risk of Paradoxical Embolism) score assigns points as follows:

| Factor | Points |
|---|---|
| Age 18-29 | 1 |
| Age 30-39 | 2 |
| Age 40-49 | 3 |
| Age 50-59 | 4 |
| Age 60-69 | 5 |
| Age ≥70 | 0 |
| No hypertension (history or on treatment) | 1 |
| No diabetes (by history or on treatment) | 1 |
| Non-smoker (never smoker or remote ex-smoker) | 1 |
| No prior stroke or TIA (before index event) | 1 |
| Cortical stroke on imaging | 1 |

Maximum RoPE Score = 10

Note: Higher RoPE scores indicate fewer conventional vascular risk factors, suggesting the PFO may be more likely to be causally related to the stroke.

### Step 2: Determine High-Risk PFO Features
High-risk PFO features include:
- **Large shunt size** (≥20 microbubbles on bubble study, or moderate-to-large shunt on TEE/TTE)
- **Atrial septal aneurysm (ASA)** (septal excursion ≥10 mm)

If EITHER is present, the PFO is classified as high-risk.

### Step 3: Apply PASCAL Classification

| RoPE Score | High-Risk PFO | PASCAL Classification |
|---|---|---|
| ≥7 | Yes | **Probable** |
| ≥7 | No | **Possible** |
| <7 | Yes | **Possible** |
| <7 | No | **Unlikely** |

## Interpretation

- **Probable**: The PFO is likely causally related to the stroke. Consider PFO closure for secondary prevention in addition to antithrombotic therapy.
- **Possible**: The PFO may be causally related. Consider PFO closure based on shared decision-making between neurology and cardiology, integrating the full diagnostic work-up.
- **Unlikely**: The PFO is unlikely to be causally related to the stroke. Focus on alternative etiologies and guideline-directed antithrombotic and vascular risk-factor management; PFO closure may not be beneficial.

## Critical Actions
Always exclude other or contributing stroke mechanisms (e.g., atrial fibrillation, hypercoagulable states) before attributing causality to the PFO.

## References
1. Kent DM, et al. An Index-Guided Approach to the Diagnosis of PFO-Associated Stroke. J Am Coll Cardiol. 2021;78(21):2099-2108.
2. Saver JL, et al. PFO-Associated Stroke Causal Likelihood (PASCAL) Classification System. Stroke. 2022.
3. MDCalc: PFO-Associated Stroke Causal Likelihood (PASCAL) Classification System. https://www.mdcalc.com/calc/10619

## How to Run

bash
python "PFO-Associated Stroke Causal Likelihood (PASCAL) Classification System/scripts/main.py" --patient_id <PATIENT_ID>
