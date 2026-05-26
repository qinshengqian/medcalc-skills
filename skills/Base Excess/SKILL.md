---
name: Base Excess
description: Calculates Standard Base Excess (SBE) from arterial blood gas values to quantify the metabolic acid-base burden independent of respiratory compensation.
inputs:
  - name: pH
    type: float
    description: Arterial blood pH
  - name: HCO3
    type: float
    description: Arterial bicarbonate concentration in mEq/L
  - name: PaCO2
    type: float
    description: Arterial partial pressure of carbon dioxide in mmHg
outputs:
  - name: standard_base_excess
    type: float
    description: Standard Base Excess (SBE) in mEq/L, negative values indicate metabolic acidosis, positive values indicate metabolic alkalosis
  - name: bicarbonate_deficit
    type: float
    description: Bicarbonate deficit in mEq/L (normal HCO3 of 24 minus patient HCO3)
  - name: interpretation
    type: string
    description: Clinical interpretation of the base excess result
---

# Base Excess

## Description
Base Excess (BE) quantifies the amount of strong acid or base required to titrate blood back to pH 7.40 at PaCO2 of 40 mmHg and temperature of 37°C. It isolates the metabolic component of acid-base disturbances from respiratory influences.

**Standard Base Excess (SBE)** is calculated at an assumed hemoglobin of 5 g/dL (representing the average hemoglobin concentration of the extracellular fluid), making it independent of the patient's actual hemoglobin and a more reliable indicator of the whole-body metabolic acid-base status.

## Clinical Use Case
- Quantifying the magnitude of metabolic acidosis or alkalosis
- Assessing severity of metabolic acid burden in mixed acid-base disorders
- Guiding bicarbonate replacement therapy
- Monitoring response to treatment over time
- Evaluating patients with lethargy, somnolence, or respiratory depression in the context of metabolic derangements

## Calculation Steps

### Standard Base Excess (Van Slyke Equation at Hb = 5 g/dL)

SBE = 0.9287 × (HCO3 − 24.407 + 14.835 × (7.4 − pH))

Where:
- HCO3 = measured arterial bicarbonate (mEq/L)
- pH = measured arterial pH
- Normal HCO3 = 24.407 mEq/L

### Simplified Base Excess Approximation

BE ≈ HCO3 − 24.4 + 16.2 × (7.40 − pH)

### Bicarbonate Deficit

HCO3 deficit = 24 − HCO3 (mEq/L)

## Interpretation

| SBE Value (mEq/L) | Interpretation |
|-------------------|----------------|
| -2 to +2          | Normal (no significant metabolic disturbance) |
| -3 to -5          | Mild metabolic acidosis |
| -6 to -9          | Moderate metabolic acidosis |
| -10 to -14        | Severe metabolic acidosis |
| ≤ -15             | Very severe metabolic acidosis; consider aggressive intervention |
| +3 to +5          | Mild metabolic alkalosis |
| +6 to +9          | Moderate metabolic alkalosis |
| ≥ +10             | Severe metabolic alkalosis |

**Key Clinical Points:**
- SBE reflects the metabolic component of acid-base disturbances
- In mixed disorders, SBE helps isolate the metabolic burden
- A negative SBE with elevated PaCO2 (above expected compensation) confirms concurrent metabolic acidosis and respiratory acidosis
- Bicarbonate deficit represents the total mEq/L deficit; SBE accounts for buffering and is typically a smaller magnitude

## References
1. Siggaard-Andersen O. The Van Slyke equation. Scand J Clin Lab Invest. 1977.
2. Narins RG, Emmett M. Simple and mixed acid-base disorders: a practical approach. Medicine. 1980;59:161-187.
3. Kellum JA. Disorders of acid-base balance. Crit Care Med. 2007;35(11):2630-2636.

## How to Run

bash
python Base\ Excess/scripts/main.py --patient_id <PATIENT_ID>
