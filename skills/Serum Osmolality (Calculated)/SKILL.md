---
name: Serum Osmolality (Calculated)
description: Calculates serum osmolality using the standard formula 2×Na + Glucose/18 + BUN/2.8
inputs:
  - name: sodium
    type: float
    description: Serum sodium concentration in mEq/L
  - name: glucose
    type: float
    description: Serum glucose concentration in mg/dL
  - name: bun
    type: float
    description: Blood urea nitrogen concentration in mg/dL
outputs:
  - name: serum_osmolality
    type: float
    description: Calculated serum osmolality in mOsm/kg
  - name: osmolar_gap
    type: float
    description: Osmolar gap (measured - calculated) in mOsm/kg, if measured osmolality is available
---

# Serum Osmolality (Calculated)

## Description
Serum osmolality is a measure of the solute concentration in the blood, reflecting the body's hydration status and electrolyte balance. The calculated (estimated) serum osmolality uses routinely available lab values.

## Clinical Use Case
- Assessing hydration status and fluid balance
- Evaluating suspected hypo- or hyperosmolar states
- Guiding fluid management in critically ill patients
- Detecting osmolar gaps (difference between measured and calculated osmolality) to identify unmeasured osmoles (e.g., toxic alcohols)
- Anticipating problematic osmotic shifts during aggressive IV hydration

## Calculation Steps
1. Obtain serum sodium (Na) in mEq/L
2. Obtain serum glucose in mg/dL
3. Obtain blood urea nitrogen (BUN) in mg/dL
4. Apply the standard formula:
   **Serum Osmolality = 2 × [Na] + [Glucose]/18 + [BUN]/2.8**

Where:
- Glucose is divided by 18 to convert from mg/dL to mmol/L
- BUN is divided by 2.8 to convert from mg/dL to mmol/L

## Interpretation
- **Normal range**: 275–295 mOsm/kg
- **< 275 mOsm/kg**: Hypoosmolar — may indicate fluid overload, SIADH, or hyponatremia
- **> 295 mOsm/kg**: Hyperosmolar — may indicate dehydration, hyperglycemia, hypernatremia, or uremia
- **Osmolar gap** (measured − calculated) > 10 mOsm/kg suggests presence of unmeasured osmoles

## How to Run
bash
python "Serum Osmolality (Calculated)/scripts/main.py" --patient_id <PATIENT_ID>



## References
- Bhagat CI, Garcia-Webb P. Calculated osmolality revisited. Clin Chem. 1984;30(10):1703-1704.
- Tietz NW. Clinical Guide to Laboratory Tests. 3rd ed. Philadelphia: WB Saunders; 1995.