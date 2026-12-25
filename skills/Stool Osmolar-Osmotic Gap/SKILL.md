---
name: Stool Osmolar/Osmotic Gap
description: Calculates the stool osmotic gap to differentiate between osmotic and secretory diarrhea mechanisms
inputs:
  - name: stool_sodium
    type: float
    description: Stool sodium concentration in mEq/L
  - name: stool_potassium
    type: float
    description: Stool potassium concentration in mEq/L
  - name: stool_osmolality
    type: float
    description: Stool osmolality in mOsm/kg
outputs:
  - name: stool_osmotic_gap
    type: float
    description: Calculated stool osmotic gap in mOsm/kg
  - name: interpretation
    type: string
    description: Classification of diarrhea mechanism (secretory, osmotic, or mixed)
---

# Stool Osmolar/Osmotic Gap

## Description
The stool osmotic gap helps differentiate between osmotic and secretory mechanisms of diarrhea. It is calculated by subtracting the contribution of measured stool electrolytes (sodium and potassium, with their accompanying anions) from the total stool osmolality.

## Clinical Use Case
This calculator is used when evaluating a patient with diarrhea to determine whether the mechanism is primarily osmotic (due to unabsorbed solutes like lactose, magnesium, or laxatives) or secretory (due to active ion secretion as seen in inflammatory bowel disease, infections, or neuroendocrine tumors). This distinction guides further workup and treatment.

## Calculation Steps
1. Obtain stool sodium (mEq/L), stool potassium (mEq/L), and stool osmolality (mOsm/kg) from laboratory results.
2. Calculate the contribution of measured electrolytes: 2 × (Stool Na⁺ + Stool K⁺). The factor of 2 accounts for accompanying anions.
3. Calculate the Stool Osmotic Gap: Stool Osmolality - 2 × (Stool Na⁺ + Stool K⁺)
4. Interpret the result based on the gap value.

## Interpretation
- **Stool Osmotic Gap < 50 mOsm/kg**: Secretory diarrhea — the stool osmolality is largely accounted for by electrolytes, suggesting active ion secretion (e.g., inflammatory bowel disease, VIPoma, cholera, bile acid malabsorption).
- **Stool Osmotic Gap 50–100 mOsm/kg**: Mixed/indeterminate — both osmotic and secretory components may be contributing.
- **Stool Osmotic Gap > 100 mOsm/kg**: Osmotic diarrhea — unmeasured solutes are contributing significantly to stool osmolality (e.g., lactose intolerance, magnesium laxatives, carbohydrate malabsorption, osmotic laxatives).

### Additional Considerations
- Normal stool osmolality should approximate plasma osmolality (~290 mOsm/kg).
- A stool osmolality significantly higher than 290 mOsm/kg may indicate improper sample handling (fermentation in vitro) or factitious diarrhea.
- A stool osmolality significantly lower than 290 mOsm/kg may suggest dilution with water or urine (factitious diarrhea).

## References
1. Fine KD, Santa Ana CA, Fordtran JS. Diagnosis of magnesium-induced diarrhea. N Engl J Med. 1991;324(15):1012-1017.
2. Steffer KJ, Santa Ana CA, Cole JA, Fordtran JS. The practical value of comprehensive stool analysis in detecting the cause of idiopathic chronic diarrhea. Gastroenterol Clin North Am. 2012;41(3):539-560.
3. Schiller LR. Diarrhea. Med Clin North Am. 2000;84(5):1259-1274.

## How to Run
bash
python Stool Osmolar-Osmotic Gap/scripts/main.py --patient_id <PATIENT_ID>
