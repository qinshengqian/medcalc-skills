---
name: Bicarbonate Deficit
description: Calculates the bicarbonate deficit in metabolic acidosis to guide replacement therapy
inputs:
  - name: weight_kg
    type: float
    description: Patient weight in kilograms
  - name: measured_hco3
    type: float
    description: Measured serum bicarbonate level in mEq/L
outputs:
  - name: bicarbonate_deficit
    type: float
    description: Bicarbonate deficit in mEq
---

# Bicarbonate Deficit

## Description
The Bicarbonate Deficit calculator estimates the total body deficit of bicarbonate in patients with metabolic acidosis. This helps guide bicarbonate replacement therapy as a bridge while treating the underlying cause.

## Clinical Use Case
Used in the emergency department or ICU when managing patients with severe metabolic acidosis (e.g., toxic ingestions like methanol/ethylene glycol, diabetic ketoacidosis, lactic acidosis) to determine how much sodium bicarbonate to administer.

## Calculation Steps
1. Obtain the patient's weight in kg
2. Obtain the measured serum bicarbonate (HCO3-) in mEq/L from ABG or chemistry panel
3. Set the target normal HCO3- = 24 mEq/L
4. Apply the formula:
   **Bicarbonate Deficit (mEq) = 0.4 × Weight(kg) × (Normal HCO3 - Measured HCO3)**
   - 0.4 represents the apparent volume of distribution of bicarbonate (~40% of total body weight)

## Interpretation
- The result represents the total mEq of bicarbonate needed to correct the deficit to normal (24 mEq/L)
- In clinical practice, it is NOT recommended to correct the full deficit at once
- Typically, only 50% of the calculated deficit is given initially, then reassess with repeat ABG/bicarbonate
- Over-correction can lead to volume overload, hypernatremia, overshoot alkalosis, and paradoxical intracellular acidosis
- Bicarbonate therapy is generally considered when pH < 7.10 or HCO3- < 10 mEq/L in severe metabolic acidosis
- Bicarbonate is a bridge therapy — the definitive treatment is addressing the underlying cause (e.g., fomepizole/ethanol for toxic alcohol ingestion, dialysis)

## How to Run
bash
python "Bicarbonate Deficit/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Rose BD, Post TW. Clinical Physiology of Acid-Base and Electrolyte Disorders. 5th ed.
- Sabatine MS. Pocket Medicine. 7th ed.
- UpToDate: Bicarbonate therapy in severe metabolic acidosis
