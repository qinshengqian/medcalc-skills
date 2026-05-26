---
name: A-a O₂ Gradient
description: Calculates the Alveolar-arterial oxygen gradient (A-a gradient) to assess gas exchange efficiency and differentiate V/Q mismatch from true shunt in patients with respiratory failure.
inputs:
  - name: PaO2
    type: float
    description: Partial pressure of oxygen in arterial blood (mmHg)
  - name: PaCO2
    type: float
    description: Partial pressure of carbon dioxide in arterial blood (mmHg)
  - name: FiO2
    type: float
    description: Fraction of inspired oxygen (as decimal, e.g. 0.40 for 40%)
  - name: age
    type: integer
    description: Patient age in years (for age-adjusted expected A-a gradient)
outputs:
  - name: PAO2
    type: float
    description: Calculated alveolar partial pressure of oxygen (mmHg)
  - name: Aa_gradient
    type: float
    description: Alveolar-arterial oxygen gradient (mmHg)
  - name: expected_Aa_gradient
    type: float
    description: Age-adjusted expected A-a gradient (mmHg)
  - name: ratio_observed_to_expected
    type: float
    description: Ratio of observed to expected A-a gradient
---

# A-a O₂ Gradient

## Description
The Alveolar-arterial (A-a) oxygen gradient quantifies the difference between the oxygen partial pressure in the alveoli (PAO2) and the oxygen partial pressure in arterial blood (PaO2). It is a sensitive measure of gas exchange efficiency and helps differentiate between hypoventilation (where the gradient is normal) and V/Q mismatch or shunt (where the gradient is elevated).

## Clinical Use Case
- Evaluating the cause of hypoxemia in ICU patients
- Assessing severity of gas exchange impairment in ARDS, pneumonia, pulmonary embolism
- Determining whether infiltrates are causing significant shunt vs. V/Q mismatch
- Helping guide decisions about weaning readiness and recruitment strategies

## Calculation Steps

### Step 1: Calculate PAO2 (Alveolar Gas Equation)

PAO2 = FiO2 × (Patm - PH2O) - (PaCO2 / RQ)

Where:
- Patm = 760 mmHg (atmospheric pressure at sea level)
- PH2O = 47 mmHg (water vapor pressure at 37°C)
- RQ = 0.8 (respiratory quotient under normal conditions)

### Step 2: Calculate A-a Gradient

A-a Gradient = PAO2 - PaO2


### Step 3: Calculate Age-Adjusted Expected A-a Gradient

Expected A-a Gradient = (Age / 4) + 4 mmHg

This formula applies to patients breathing room air. On supplemental oxygen, the expected gradient is somewhat higher, but this provides a useful reference.

## Interpretation

| A-a Gradient | Interpretation |
|---|---|
| Normal (≤ expected) | Hypoxemia likely due to hypoventilation or low FiO2 |
| Mildly elevated | Mild V/Q mismatch |
| Moderately elevated (2-4× expected) | Significant V/Q mismatch, early shunt |
| Severely elevated (>4× expected) | Marked shunt, severe V/Q mismatch (ARDS, large intrapulmonary shunt) |

### Key Clinical Points
- Normal A-a gradient on room air: ~10-15 mmHg in young adults, increases with age
- A markedly elevated gradient in the context of bilateral infiltrates suggests significant intrapulmonary shunt
- If the gradient is disproportionately high relative to the P/F ratio, it suggests true shunt physiology rather than simple V/Q mismatch
- For weaning decisions: a substantially elevated A-a gradient suggests ongoing gas exchange impairment that may need recruitment before SBT

## References
1. West JB. Respiratory Physiology: The Essentials. 10th ed. Lippincott Williams & Wilkins; 2016.
2. Marino PL. The ICU Book. 4th ed. Lippincott Williams & Wilkins; 2014.
3. Lanken PN. Approach to the patient with respiratory disease. In: Fishman's Pulmonary Diseases and Disorders. 5th ed.

## How to Run
bash
python A-a\ O₂\ Gradient/scripts/main.py --patient_id <PATIENT_ID> --fio2 <FIO2_DECIMAL>

Optional CLI overrides (use when values are not in the database or need manual entry):
- `--fio2`: FiO2 as decimal (e.g. 0.40 for 40%) — frequently needed as FiO2 is a ventilator setting not typically stored in lab results
- `--pao2`: PaO2 in mmHg
- `--paco2`: PaCO2 in mmHg

Example:
python A-a\ O₂\ Gradient/scripts/main.py --patient_id P000357 --fio2 0.40

Optional overrides (useful when FiO2 or ABG values are not in the database):
python A-a\ O₂\ Gradient/scripts/main.py --patient_id <PATIENT_ID> --fio2 0.30 --pao2 95 --paco2 42
