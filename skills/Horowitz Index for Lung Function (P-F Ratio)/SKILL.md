---
name: Horowitz Index for Lung Function (P/F Ratio)
description: Calculates the PaO2/FiO2 ratio (Horowitz Index) to assess the severity of oxygenation impairment and classify ARDS.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to query the EHR database for PaO2 and FiO2 values.
outputs:
  - name: pao2
    type: float
    description: Arterial partial pressure of oxygen in mmHg
  - name: fio2_percent
    type: float
    description: Fraction of inspired oxygen as a percentage
  - name: fio2_fraction
    type: float
    description: Fraction of inspired oxygen as a decimal (0-1)
  - name: pf_ratio
    type: float
    description: The PaO2/FiO2 ratio (Horowitz Index) in mmHg
  - name: severity
    type: string
    description: Clinical severity classification based on the P/F ratio
---

# Horowitz Index for Lung Function (P/F Ratio)

## Description
The Horowitz Index, also known as the P/F ratio, is a widely used clinical metric that compares the arterial partial pressure of oxygen (PaO2) to the fraction of inspired oxygen (FiO2). It provides a simple, quick assessment of the severity of oxygenation impairment at the alveolar-capillary level.

## Clinical Use Case
The P/F ratio is the cornerstone of the Berlin Definition for classifying Acute Respiratory Distress Syndrome (ARDS) severity. It is used in:
- Emergency department triage for patients with respiratory distress
- ICU admission decisions
- Guiding ventilatory support strategies
- Prognostication in COVID pneumonia and other causes of ARDS

## Calculation Steps
1. Obtain the most recent arterial blood gas (ABG) result for PaO2 (in mmHg)
2. Obtain the FiO2 at the time of ABG sampling (as a percentage)
3. Convert FiO2 from percentage to decimal fraction (divide by 100)
4. Calculate P/F Ratio = PaO2 (mmHg) / FiO2 (fraction)
5. Classify severity based on Berlin criteria

## Interpretation
| P/F Ratio (mmHg) | Classification |
|-------------------|----------------|
| > 400 | Normal lung function |
| 300 - 400 | Acute lung injury (mild) |
| 200 - 300 | Mild ARDS |
| 100 - 200 | Moderate ARDS |
| < 100 | Severe ARDS |

**Key thresholds:**
- P/F < 300: Meets criteria for ARDS (if bilateral opacities present and not fully explained by cardiac failure)
- P/F < 100: Severe ARDS — consider prone positioning, neuromuscular blockade, and possibly ECMO

## References
- ARDS Definition Task Force. Acute respiratory distress syndrome: the Berlin Definition. JAMA. 2012;307(23):2526-2533.
- Horovitz JH, Carrico CJ, Shires GT. Pulmonary response to major injury. Arch Surg. 1974;108(3):349-355.

## How to Run
bash
python "Horowitz Index for Lung Function (P-F Ratio)/scripts/main.py" --patient_id <PATIENT_ID> --fio2 <FIO2_PERCENT>

- `--patient_id` (required): Patient ID to query from EHR database
- `--fio2` (optional): FiO2 as percentage (e.g., 80 for 80%). Provide this when the patient's FiO2 is known from clinical context but not recorded in the database. If omitted and no FiO2 found in the database, defaults to room air (21%).
