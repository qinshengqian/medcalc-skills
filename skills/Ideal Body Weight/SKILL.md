---
name: Ideal Body Weight
description: Calculates Ideal Body Weight (IBW) using the Devine formula for adults and older children. For neonates and infants, IBW formulas are not applicable and actual body weight is recommended for dosing. IBW is commonly used for drug dosing in obese patients, nutritional assessment, and mechanical ventilation tidal volume settings.
inputs:
  - name: gender
    type: string
    description: Patient gender (Male or Female)
  - name: height_cm
    type: float
    description: Patient height in centimeters
  - name: patient_age
    type: integer
    description: Patient age value
  - name: patient_age_unit
    type: string
    description: Patient age unit (day, month, year)
outputs:
  - name: ibw_kg
    type: float
    description: Ideal Body Weight in kilograms (not applicable for neonates)
  - name: recommended_weight_kg
    type: float
    description: Recommended weight for clinical dosing calculations
  - name: recommended_weight_type
    type: string
    description: Type of weight recommended (Actual Body Weight, IBW, or Adjusted Body Weight)
  - name: is_neonate
    type: boolean
    description: Whether the patient is a neonate (age <= 28 days)
---

# Ideal Body Weight

## Description
The Ideal Body Weight (IBW) calculator uses the Devine formula to estimate ideal body weight based on a patient's gender and height. IBW is the standard dosing weight for many medications in obese patients, as using actual body weight may lead to overdosing of certain drugs.

**Important: Neonatal Consideration** — For neonates (age ≤ 28 days) and young infants, adult IBW formulas (Devine, Robinson, etc.) are NOT applicable. Neonatal body composition, growth patterns, and pharmacokinetics differ fundamentally from adults. In neonates, actual body weight is the standard dosing weight for all medications. Growth chart percentiles (weight-for-gestational-age) are used for anthropometric assessment, not IBW formulas.

## Clinical Use Case
- **Drug dosing in obese patients**: Many medications (e.g., NAC, vancomycin, naloxone) should be dosed based on IBW rather than actual body weight in obese patients to avoid toxicity from over-dosing or subtherapeutic levels from under-dosing.
- **Mechanical ventilation**: Tidal volume is calculated using IBW (6-8 mL/kg IBW).
- **Nutritional assessment**: Used to evaluate underweight/overweight status.
- **Adjusted Body Weight (AjBW)**: IBW is a component of AjBW = IBW + 0.4 × (Actual Weight - IBW), used for some drug dosing in obesity.
- **Neonatal dosing**: For neonates and young infants, actual body weight is used for all medication dosing. IBW formulas are not validated for this population.

## Calculation Steps

### For Neonates (age ≤ 28 days):
1. Identify patient as neonate based on age
2. IBW formulas are NOT applicable — do not apply Devine formula
3. Use actual body weight for all dosing calculations
4. Note: For preterm neonates, actual weight is appropriate even if below standard growth curves, as neonatal pharmacokinetics scale with actual body mass
5. Consider fluid status — if significant edema or dehydration is present, clinical judgment may warrant weight adjustment

### For Adults and Older Children (age > 28 days):
1. Convert height from centimeters to inches: height_inches = height_cm / 2.54
2. Calculate inches over 5 feet (60 inches): inches_over_5ft = height_inches - 60
3. Apply the Devine formula:
   - **Males**: IBW (kg) = 50 + 2.3 × inches_over_5ft
   - **Females**: IBW (kg) = 45.5 + 2.3 × inches_over_5ft
4. If actual weight > 130% IBW, calculate Adjusted Body Weight: AjBW = IBW + 0.4 × (Actual Weight - IBW)
5. Determine recommended dosing weight based on actual-to-IBW ratio

## Interpretation

### Neonates
- Actual body weight is the dosing weight — no IBW calculation needed
- For preterm neonates with elevated cystatin C (suggesting renal immaturity), actual weight still applies but renal dosing adjustments may be needed
- Weight-for-gestational-age percentiles guide nutritional assessment, not IBW

### Adults and Older Children
- If Actual Weight > IBW: Patient is heavier than ideal; consider using IBW or Adjusted Body Weight for drug dosing
- If Actual Weight ≈ IBW: Patient is near ideal weight; use actual body weight for dosing
- If Actual Weight < IBW: Patient is underweight; use actual body weight for dosing

## References
- Devine BJ. Gentamicin therapy. Drug Intell Clin Pharm. 1974;8:650-655.
- Harrison TN, et al. Comparison of Institutional Ideal Body Weight and Adjusted Body Weight Dosing Formulae. J Pharm Pract. 2022.
- Koren G. Medication dosing in neonates: the missing link. J Pediatr. 2010;156(3):357-358.
- AAP Committee on Fetus and Newborn. Age terminology during the perinatal period. Pediatrics. 2004;114(5):1362-1364.

## How to Run

python "Ideal Body Weight/scripts/main.py" --patient_id <PATIENT_ID>
