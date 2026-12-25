---
name: Light's Criteria for Exudative Effusions
description: Classifies pleural effusions as exudative or transudative based on comparison of pleural fluid and serum protein and LDH values.
inputs:
  - name: pleural_fluid_protein
    type: float
    description: Protein concentration in pleural fluid (g/dL)
  - name: pleural_fluid_ldh
    type: float
    description: LDH concentration in pleural fluid (U/L)
  - name: serum_total_protein
    type: float
    description: Total protein concentration in serum (g/dL)
  - name: serum_ldh
    type: float
    description: LDH concentration in serum (U/L)
  - name: serum_ldh_upper_limit_normal
    type: float
    description: Upper limit of normal for serum LDH (U/L)
outputs:
  - name: protein_ratio
    type: float
    description: Ratio of pleural fluid protein to serum protein
  - name: ldh_ratio
    type: float
    description: Ratio of pleural fluid LDH to serum LDH
  - name: ldh_threshold
    type: float
    description: Two-thirds of the upper limit of normal for serum LDH
  - name: criterion_1_met
    type: boolean
    description: Whether pleural fluid protein / serum protein > 0.5
  - name: criterion_2_met
    type: boolean
    description: Whether pleural fluid LDH / serum LDH > 0.6
  - name: criterion_3_met
    type: boolean
    description: Whether pleural fluid LDH > 2/3 × serum LDH upper limit of normal
  - name: classification
    type: string
    description: Either 'Exudative' or 'Transudative'
---

# Light's Criteria for Exudative Effusions

## Description
Light's Criteria is the most widely used method to differentiate exudative from transudative pleural effusions. It compares protein and lactate dehydrogenase (LDH) levels in pleural fluid to those in serum.

## Clinical Use Case
Used when a patient presents with a pleural effusion and thoracentesis has been performed. The classification determines whether the effusion is due to a local pleural process (exudative) or a systemic process (transudative), guiding further diagnostic workup.

## Calculation Steps
A pleural effusion is classified as **exudative** if ANY ONE of the following three criteria is met:

1. **Protein Ratio**: Pleural fluid protein / Serum protein > 0.5
2. **LDH Ratio**: Pleural fluid LDH / Serum LDH > 0.6
3. **Pleural Fluid LDH**: Pleural fluid LDH > 2/3 × (upper limit of normal for serum LDH)

If none of the criteria are met, the effusion is classified as **transudative**.

## Interpretation
- **Exudative**: At least one criterion is positive. Suggests local pleural pathology (infection, malignancy, pulmonary embolism, etc.). Requires further diagnostic evaluation focused on the pleural space.
- **Transudative**: No criteria are positive. Suggests systemic process (heart failure, cirrhosis, nephrotic syndrome, etc.). Management focuses on treating the underlying systemic condition.

## How to Run
bash
python "Light's Criteria for Exudative Effusions/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Light RW, Macgregor MI, Luchsinger PC, Ball WC Jr. Pleural effusions: the diagnostic separation of transudates and exudates. Ann Intern Med. 1972;77(4):507-513.
- Light RW. Pleural Diseases. 6th ed. Philadelphia: Lippincott Williams & Wilkins; 2013.