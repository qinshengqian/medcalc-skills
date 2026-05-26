---
name: Severe Community-Acquired Pneumonia (SCAP) Score
description: Predicts risk of adverse outcomes (mortality, need for mechanical ventilation, septic shock) in ED patients with community-acquired pneumonia
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR system
outputs:
  - name: scap_score
    type: integer
    description: Total SCAP score (0-59)
  - name: risk_category
    type: string
    description: Risk stratification based on score
---

# Severe Community-Acquired Pneumonia (SCAP) Score

## Description
The SCAP Score is a clinical prediction rule for severe community-acquired pneumonia that predicts the risk of adverse outcomes including hospital mortality, need for mechanical ventilation, and development of septic shock in patients presenting to the emergency department with CAP.

## Clinical Use Case
Used in the emergency department or upon ICU admission to assess the severity of community-acquired pneumonia and determine the need for ICU-level care, intensive respiratory support, and vasopressor therapy. Particularly useful for resource allocation and disposition decisions.

## Calculation Steps
The SCAP Score is calculated by summing the following weighted criteria:

| Criterion | Points |
|-----------|--------|
| Arterial pH < 7.30 | +13 |
| Systolic blood pressure < 90 mmHg | +11 |
| Respiratory rate > 30 breaths/min | +9 |
| PaO2 < 54 mmHg (or PaO2/FiO2 < 250 mmHg) | +6 |
| BUN > 30 mg/dL (> 10.7 mmol/L) | +5 |
| Altered mental status (e.g., confusion) | +5 |
| Age ≥ 80 years | +5 |
| Multilobar/bilateral infiltrates on X-ray | +5 |

**Total possible score: 0–59**

## Interpretation
- **Score ≥ 10**: High risk for severe CAP — ICU admission strongly recommended
- **Score 3–9**: Moderate risk — consider ICU admission; close monitoring required
- **Score 0–2**: Low risk — floor admission may be appropriate

Higher scores are associated with progressively greater risk of mortality, need for mechanical ventilation, and septic shock.

## Data Sources (EHR)
- **patient_information**: Age (birth_date)
- **vital_signs**: Systolic blood pressure, respiratory rate
- **laboratory_result**: Arterial pH, PaO2, FiO2, BUN
- **examination_report**: Chest X-ray findings (multilobar/bilateral opacities)
- **diagnostic_record**: Altered mental status (from clinical notes/diagnoses)

## How to Run
bash
python "Severe Community-Acquired Pneumonia SCAP Score/scripts/main.py" --patient_id <PATIENT_ID>


## References
- España PP, Capelastegui A, Gorordo I, et al. Development and validation of a clinical prediction rule for severe community-acquired pneumonia. *Am J Respir Crit Care Med*. 2006;174(11):1249-1256.
- MDCalc: Severe Community-Acquired Pneumonia (SCAP) Score. https://www.mdcalc.com/calc/10280/severe-community-acquired-pneumonia-scap-score