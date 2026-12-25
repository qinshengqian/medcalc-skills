---
name: A-a Gradient (Alveolar-arterial Oxygen Gradient)
description: Calculates the alveolar-arterial oxygen gradient to assess the efficiency of gas exchange and identify shunt or V/Q mismatch, with interpretation for age and PCP corticosteroid decision-making.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier for looking up ABG values and demographics from the EHR
outputs:
  - name: PAO2
    type: float
    description: Calculated alveolar partial pressure of oxygen (mmHg)
  - name: Aa_gradient
    type: float
    description: Alveolar-arterial oxygen gradient (mmHg)
  - name: expected_Aa_age
    type: float
    description: Expected A-a gradient based on patient age (age/4 + 4)
  - name: pcp_steroids_indicated
    type: boolean
    description: Whether adjunctive corticosteroids are indicated for PCP (PaO2 < 70 or A-a gradient > 35)
---

# A-a Gradient (Alveolar-arterial Oxygen Gradient)

## Description
The A-a gradient quantifies the difference between the alveolar partial pressure of oxygen (PAO2) and the arterial partial pressure of oxygen (PaO2). It is a key measure of gas exchange efficiency and helps distinguish between hypoxemia due to hypoventilation (normal A-a gradient) versus V/Q mismatch or shunt (elevated A-a gradient).

## Clinical Use Case
- Evaluating the severity of gas exchange impairment in pneumonia, ARDS, pulmonary embolism, and PCP
- Determining the need for adjunctive corticosteroids in Pneumocystis pneumonia (PCP)
- Differentiating causes of hypoxemia

## Calculation Steps
1. **Determine FiO2**: Use 0.21 for room air, or the prescribed FiO2 for patients on supplemental oxygen
2. **Calculate PAO2** using the alveolar gas equation:
   PAO2 = FiO2 × (Patm - PH2O) - (PaCO2 / RQ)
   - Patm = 760 mmHg (at sea level)
   - PH2O = 47 mmHg (water vapor pressure at 37°C)
   - RQ = 0.8 (respiratory quotient, typical mixed diet)
3. **Calculate A-a Gradient**:
   A-a Gradient = PAO2 - PaO2
4. **Calculate Expected A-a Gradient for age**:
   Expected A-a = (Age / 4) + 4 mmHg
5. **PCP Corticosteroid Indication**:
   Adjunctive corticosteroids are indicated if PaO2 < 70 mmHg OR A-a gradient > 35 mmHg

## Interpretation
- **Normal A-a gradient**: Approximately (Age/4) + 4 mmHg on room air
- **Elevated A-a gradient**: Suggests V/Q mismatch, shunt, or diffusion impairment
- **PCP corticosteroids**: Indicated when PaO2 < 70 mmHg or A-a gradient > 35 mmHg

## References
- West JB. Respiratory Physiology: The Essentials. 10th ed.
- NIH-IDA Panel: Consensus Statement on PCP management
- MDCalc A-a Gradient Calculator

## How to Run
bash
python "A-a Gradient/scripts/main.py" --patient_id <PATIENT_ID>
