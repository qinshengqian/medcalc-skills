---
name: Henderson-Hasselbalch Equation
description: Verifies internal consistency of arterial blood gas (ABG) values by calculating expected pH from measured PaCO2 and bicarbonate using the Henderson-Hasselbalch equation.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to query ABG values from the EHR database.
outputs:
  - name: measured_pH
    type: float
    description: The pH value measured from the arterial blood gas.
  - name: calculated_pH
    type: float
    description: The pH value calculated from PaCO2 and HCO3 using the Henderson-Hasselbalch equation.
  - name: pH_difference
    type: float
    description: The absolute difference between measured and calculated pH.
  - name: h_plus_concentration
    type: float
    description: The hydrogen ion concentration calculated using the Henderson equation (nmol/L).
  - name: is_consistent
    type: boolean
    description: Whether the ABG values are internally consistent (pH difference < 0.02 typically, <0.05 acceptable).
---

# Henderson-Hasselbalch Equation

## Description
The Henderson-Hasselbalch equation describes the relationship between pH, bicarbonate (HCO3-), and the partial pressure of carbon dioxide (PaCO2) in the bicarbonate buffer system. It is used to verify the internal consistency of arterial blood gas (ABG) measurements.

The equation is:
**pH = pKa + log10([HCO3-] / (α × PaCO2))**

Where:
- pKa = 6.1 (dissociation constant of carbonic acid at 37°C)
- α = 0.03 (solubility coefficient of CO2 in plasma, mmol/L/mmHg)
- HCO3- = bicarbonate concentration (mEq/L)
- PaCO2 = partial pressure of CO2 (mmHg)

An alternative and clinically useful form is the **Henderson equation**:
**[H+] = 24 × PaCO2 / HCO3-**

Where [H+] is in nmol/L, and pH = -log10([H+] × 10⁻⁹)

## Clinical Use Case
Before interpreting an ABG for acid-base diagnosis, it is essential to verify that the reported values are internally consistent. If the measured pH does not match the calculated pH (within ~0.02-0.05), there may be a laboratory error, the sample may not be arterial, or there may be a transcription error. This verification step prevents clinicians from basing clinical decisions on erroneous data.

## Calculation Steps
1. Retrieve the most recent ABG values: pH (arterial), PaCO2, and HCO3- (arterial) from the laboratory_result table.
2. Calculate expected pH using the Henderson-Hasselbalch equation: pH = 6.1 + log10(HCO3 / (0.03 × PaCO2))
3. Calculate [H+] using the Henderson equation: [H+] = 24 × PaCO2 / HCO3
4. Compare measured pH to calculated pH.
5. Determine consistency: if |measured pH - calculated pH| < 0.02, values are highly consistent; if < 0.05, values are acceptably consistent; if ≥ 0.05, values may be erroneous.

## Interpretation
- **pH difference < 0.02**: ABG values are internally consistent; proceed with acid-base interpretation with confidence.
- **pH difference 0.02–0.05**: Mild discrepancy; may reflect measurement variability but generally acceptable for clinical interpretation.
- **pH difference ≥ 0.05**: Significant inconsistency; consider laboratory error, venous sample contamination, or transcription error before proceeding with interpretation.

## References
- Henderson LJ. The theory of neutrality. J Biol Chem. 1908.
- Hasselbalch KA. Die Berechnung der Wasserstoffzahl des Blutes aus der freien und gebundenen Kohlensäure desselben. Biochem Z. 1916.
- Narins RG, Emmett M. Simple and mixed acid-base disorders: a practical approach. Medicine. 1980;59(3):161-187.

## How to Run
bash
python Henderson-Hasselbalch/scripts/main.py --patient_id <PATIENT_ID>
