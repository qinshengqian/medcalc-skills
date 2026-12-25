---
name: Pulmonary Resistance
description: Calculates airway resistance (Raw) from mechanical ventilation parameters (PIP, Pplateau, flow) to assess the resistive component of ventilator work of breathing, differentiating airway/ET tube resistance from lung elastic resistance.
inputs:
  - name: PIP
    type: float
    description: Peak inspiratory pressure in cmH2O
  - name: Pplateau
    type: float
    description: Plateau pressure in cmH2O
  - name: inspiratory_flow
    type: float
    description: Inspiratory flow rate in L/min
outputs:
  - name: Raw
    type: float
    description: Airway resistance in cmH2O/(L/s)
  - name: delta_P
    type: float
    description: Resistive pressure drop (PIP - Pplateau) in cmH2O
  - name: interpretation
    type: string
    description: Clinical interpretation of the airway resistance result
---

# Pulmonary Resistance (Airway Resistance)

## Description
Calculates airway resistance (Raw) during mechanical ventilation using the difference between peak inspiratory pressure (PIP) and plateau pressure (Pplateau) divided by inspiratory flow. This distinguishes the resistive component (airways + ET tube) from the elastic component (lung + chest wall compliance) of ventilator pressures, which is essential for weaning assessment.

## Clinical Use Case
Used when evaluating mechanically ventilated patients for:
- Weaning readiness: elevated Raw increases work of breathing during spontaneous breathing trials
- Differentiating airway resistance from decreased compliance as the cause of elevated peak pressures
- Assessing contribution of ET tube resistance vs. intrinsic airway resistance
- Identifying bronchospasm, secretions, or tube-related obstruction before extubation
- Determining if airway resistance has improved sufficiently to support liberation from ventilation

## Calculation Steps
1. Retrieve ventilator parameters from EHR: PIP, Pplateau, PEEP, VT, and inspiratory flow rate
2. Calculate resistive pressure drop: ΔP = PIP - Pplateau
3. Convert inspiratory flow from L/min to L/s: Flow(L/s) = Flow(L/min) / 60
4. Calculate airway resistance: Raw = ΔP / Flow(L/s) — units: cmH2O/(L/s)
5. Estimate ET tube resistance (based on tube size if available)
6. Calculate intrinsic Raw = Total Raw - ET tube Raw (approximate)
7. Classify severity and interpret clinical significance

## Interpretation
- Raw < 10 cmH2O/(L/s): Normal airway resistance — no significant resistive burden
- Raw 10-15 cmH2O/(L/s): Mildly elevated — may reflect ET tube resistance or mild bronchospasm
- Raw 15-20 cmH2O/(L/s): Moderately elevated — consider bronchodilators, suctioning, or larger ET tube
- Raw > 20 cmH2O/(L/s): Severely elevated — significant airway obstruction; address before weaning

## References
- Hess DR, Kacmarek RM. Essentials of Mechanical Ventilation. 4th ed. McGraw-Hill; 2020.
- Pelosi P, et al. Respiratory mechanics in ARDS: what should we know? Intensive Care Med. 2021.
- Bayes A, et al. Airway resistance during mechanical ventilation: clinical implications. Crit Care. 2019.

## How to Run

python Pulmonary\ Resistance/scripts/main.py --patient_id <PATIENT_ID>
