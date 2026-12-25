---
name: Serum Osmolality (Calculated)
description: Calculates estimated serum osmolality from sodium, glucose, and BUN using the standard clinical formula.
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
---

# Serum Osmolality (Calculated)

## Description
Serum osmolality is a measure of the solute concentration in the blood. The calculated (estimated) serum osmolality uses routinely available laboratory values to approximate the measured osmolality. It is useful for evaluating fluid and electrolyte balance, assessing osmolar gaps, and guiding fluid management strategies.

## Clinical Use Case
- Evaluating water balance disorders (hypo-osmolar vs. hyper-osmolar states)
- Calculating the osmolal gap (measured osmolality minus calculated osmolality) to screen for toxic alcohol ingestion
- Guiding fluid management in critically ill patients, especially those receiving aggressive IV hydration
- Assessing risk for osmotic shifts during tumor lysis syndrome management

## Calculation Steps
The standard formula for calculated serum osmolality is:

**Serum Osmolality = 2 × [Na⁺] + [Glucose]/18 + [BUN]/2.8**

Where:
- [Na⁺] is serum sodium in mEq/L
- [Glucose] is serum glucose in mg/dL (divided by 18 to convert mg/dL to mmol/L)
- [BUN] is blood urea nitrogen in mg/dL (divided by 2.8 to convert mg/dL to mmol/L)

Step-by-step:
1. Multiply sodium by 2 (accounts for accompanying anions)
2. Divide glucose by 18 (converts mg/dL → mmol/L)
3. Divide BUN by 2.8 (converts mg/dL → mmol/L)
4. Sum all three components

## Interpretation
- **Normal range**: 275–295 mOsm/kg
- **< 275 mOsm/kg**: Hypo-osmolar — suggests water excess or solute depletion
- **> 295 mOsm/kg**: Hyper-osmolar — suggests water deficit or solute excess
- **Osmolal gap** (if measured osmolality available): Measured − Calculated; normal < 10 mOsm/kg. Elevated gap suggests presence of unmeasured osmoles (e.g., methanol, ethylene glycol, mannitol)

### Clinical Considerations in TLS
- Rising BUN from acute kidney injury will increase calculated osmolality
- Aggressive IV hydration may shift osmolality downward — monitor for rapid changes
- If calculated osmolality is already borderline, caution with hypotonic fluids

## References
1. Hoffman RS, et al. Goldfrank's Toxicologic Emergencies, 11th ed. McGraw-Hill, 2019.
2. Reddy P, Mooradian AD. Clinical utility of calculated serum osmolality. Nephrology. 2009;14(6):577-581.
3. MDCalc. "Serum Osmolality/Osmolarity." https://www.mdcalc.com/serum-osmolality-osmolarity

## How to Run
bash
python "Serum Osmolality Calculated/scripts/main.py" --patient_id <PATIENT_ID>
