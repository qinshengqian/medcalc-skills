---
name: Horowitz Index
description: Calculates the PaO2/FiO2 ratio (Horowitz Index) to assess the severity of hypoxemia and classify ARDS severity.
inputs:
  - name: PaO2
    type: float
    description: Partial pressure of arterial oxygen in mmHg
  - name: FiO2
    type: float
    description: Fraction of inspired oxygen as a percentage (e.g., 60 for 60%)
outputs:
  - name: horowitz_index
    type: float
    description: PaO2/FiO2 ratio in mmHg
  - name: ards_classification
    type: string
    description: ARDS severity classification based on the Horowitz Index
---

# Horowitz Index (PaO2/FiO2 Ratio)

## Description
The Horowitz Index, also known as the PaO2/FiO2 ratio or P/F ratio, is a bedside metric used to quantify the degree of gas exchange impairment in the lungs. It compares the arterial partial pressure of oxygen (PaO2) to the fraction of inspired oxygen (FiO2), providing a simple measure of how effectively oxygen is transferred from the alveoli to the blood.

## Clinical Use Case
This calculator is used in critically ill patients, particularly those with suspected ARDS (Acute Respiratory Distress Syndrome), to:
- Assess the severity of hypoxemia
- Classify ARDS severity per the Berlin Definition
- Monitor trends in gas exchange over time
- Guide decisions regarding escalation of respiratory support (e.g., intubation, prone positioning, ECMO)

## Calculation Steps
1. Obtain the PaO2 value from arterial blood gas (ABG) analysis in mmHg.
2. Obtain the FiO2 value as a percentage (e.g., 60% on CPAP or ventilator).
3. Convert FiO2 from percentage to decimal fraction (e.g., 60% → 0.60).
4. Divide PaO2 by FiO2 (as decimal): Horowitz Index = PaO2 / (FiO2 / 100)

## Interpretation
| Horowitz Index (mmHg) | Interpretation |
|-----------------------|----------------|
| > 400                 | Normal gas exchange |
| 300 - 400             | Mild impairment (not ARDS) |
| 200 - 300             | Mild ARDS |
| 100 - 200             | Moderate ARDS |
| < 100                 | Severe ARDS |

## How to Run
bash
python "Horowitz Index/scripts/main.py" --patient_id <PATIENT_ID>


## References
- ARDS Definition Task Force. Acute Respiratory Distress Syndrome: The Berlin Definition. JAMA. 2012;307(23):2526–2533.
- Horowitz JH, Carrico CJ, Shires GT. Pulmonary response to major injury. Arch Surg. 1974;108(3):349-355.