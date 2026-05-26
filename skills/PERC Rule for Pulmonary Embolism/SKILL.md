---
name: PERC Rule for Pulmonary Embolism
description: The Pulmonary Embolism Rule-Out Criteria (PERC) is a clinical decision rule used to identify patients at low pretest probability for PE who can safely have PE ruled out without further diagnostic imaging.
inputs:
  - name: age
    type: integer
    description: Patient age in years
  - name: heart_rate
    type: integer
    description: Heart rate in beats per minute
  - name: oxygen_saturation
    type: float
    description: Oxygen saturation percentage on room air
  - name: hemoptysis
    type: boolean
    description: Whether the patient has coughed up blood
  - name: recent_surgery_or_immobilization
    type: boolean
    description: Whether the patient had surgery or immobilization in the past 4 weeks
  - name: previous_pe_or_dvt
    type: boolean
    description: Whether the patient has a history of prior PE or DVT
  - name: exogenous_estrogen
    type: boolean
    description: Whether the patient uses exogenous estrogen (oral contraceptives or hormone replacement therapy)
  - name: unilateral_leg_swelling
    type: boolean
    description: Whether the patient has unilateral leg swelling
outputs:
  - name: perc_score
    type: integer
    description: Number of PERC criteria met (0-8)
  - name: perc_positive
    type: boolean
    description: Whether any PERC criterion is positive (true = PE cannot be safely excluded)
  - name: interpretation
    type: string
    description: Clinical interpretation of the PERC Rule result
---

# PERC Rule for Pulmonary Embolism

## Description
The Pulmonary Embolism Rule-Out Criteria (PERC) is a validated clinical decision rule designed for patients with low pretest probability of pulmonary embolism. If all 8 PERC criteria are negative, PE can be safely ruled out without further diagnostic imaging (CT pulmonary angiography, V/Q scan, etc.).

## Clinical Use Case
The PERC Rule should be applied to patients presenting with symptoms suggestive of PE (e.g., dyspnea, chest pain, syncope) who appear to be at low pretest probability for PE based on clinical gestalt. It helps identify which patients can safely avoid unnecessary imaging and radiation exposure.

## Calculation Steps
The PERC Rule evaluates 8 criteria. Each criterion is scored as 0 (absent) or 1 (present):

1. **Age ≥ 50 years**: Patient is 50 years old or older
2. **Heart rate ≥ 100 bpm**: Tachycardia at rest
3. **Oxygen saturation < 95%**: On room air
4. **Hemoptysis**: Coughing up blood
5. **Recent surgery or immobilization**: Surgery or immobilization (bedrest ≥ 3 days) within the past 4 weeks
6. **Previous PE or DVT**: History of venous thromboembolism
7. **Exogenous estrogen**: Use of oral contraceptives or hormone replacement therapy (e.g., transdermal estrogen)
8. **Unilateral leg swelling**: Clinically apparent asymmetric lower extremity swelling

**Result**: If ANY criterion is positive, the PERC Rule is considered POSITIVE, and PE cannot be safely excluded without further testing. If ALL criteria are negative, PE can be safely ruled out with a miss rate of <2%.

## Interpretation
- **PERC Negative (score = 0)**: PE can be safely excluded without further diagnostic imaging. The probability of PE is <2%.
- **PERC Positive (score ≥ 1)**: PE cannot be safely excluded. Further workup is recommended (e.g., D-dimer, CTPA, V/Q scan).

## References
- Kline JA, Mitchell AM, Kabrhel C, Richman PB, Courtney DM. Clinical criteria to prevent unnecessary diagnostic testing in emergency department patients with suspected pulmonary embolism. J Thromb Haemost. 2004;2(8):1247-1255.
- Singh B, Mommer SK, Erwin PJ, Mascarenhas SS, Parsaik AK. Pulmonary embolism rule-out criteria (PERC) in pulmonary embolism--revisited: a systematic review and meta-analysis. Emerg Med J. 2013;30(8):701-706.

## How to Run
bash
python PERC\ Rule\ for\ Pulmonary\ Embolism/scripts/main.py --patient_id <PATIENT_ID>
