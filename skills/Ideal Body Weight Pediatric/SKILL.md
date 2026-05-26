---
name: Ideal Body Weight Pediatric
description: Calculates Ideal Body Weight (IBW) for neonates and pediatric patients using WHO weight-for-length standards and Fenton preterm growth charts. Determines appropriate dosing weight (actual vs. adjusted) based on comparison of actual weight to IBW.
inputs:
  - name: gender
    type: string
    description: Patient gender (Male or Female)
  - name: height_cm
    type: float
    description: Patient length/height in centimeters
  - name: actual_weight_kg
    type: float
    description: Patient actual body weight in kilograms
  - name: gestational_age_weeks
    type: float
    description: Corrected gestational age in weeks (for neonates)
  - name: age_days
    type: integer
    description: Chronological age in days
outputs:
  - name: ibw_kg
    type: float
    description: Ideal Body Weight in kilograms (WHO weight-for-length median)
  - name: is_over_130_percent_ibw
    type: boolean
    description: Whether actual weight exceeds 130% of IBW
  - name: adjusted_bw_kg
    type: float
    description: Adjusted Body Weight in kilograms (only meaningful if actual weight > 130% IBW)
  - name: recommended_weight
    type: string
    description: Recommended weight to use for clinical calculations
---

# Ideal Body Weight Pediatric

## Description
This calculator determines the Ideal Body Weight (IBW) for neonates and pediatric patients using age-appropriate growth standards. For neonates and infants, it uses WHO weight-for-length standards (50th percentile) as the IBW reference, since adult formulas like Devine are invalid for this population. For preterm neonates, it also references Fenton growth chart data. The calculator then determines whether actual body weight or an adjusted weight should be used for medication dosing.

## Clinical Use Case
- **Neonatal dosing**: Medication dosing in neonates is weight-based. Determining the appropriate weight is critical, especially when actual weight may not reflect lean body mass (e.g., edema, obesity).
- **Preterm neonate assessment**: Late preterm neonates may have weight that differs from term standards; Fenton charts provide GA-specific reference.
- **Renal dosing considerations**: With elevated cystatin C suggesting renal immaturity, accurate weight selection impacts drug clearance estimates.

## Calculation Steps

### Step 1: Determine IBW Using WHO Weight-for-Length Standards
For neonates and infants (length 45-110 cm), IBW is the WHO 50th percentile weight for the patient's length and gender. This replaces the Devine formula which is invalid for children.

### Step 2: Determine if Actual Weight Exceeds 130% of IBW
- threshold = 1.3 × IBW
- If actual_weight > threshold → consider adjusted weight for dosing

### Step 3: Calculate Adjusted Body Weight (if applicable)
- AdjBW = IBW + 0.4 × (Actual Weight - IBW)

### Step 4: Determine Recommended Weight
- If actual_weight ≤ 130% of IBW → Use Actual Body Weight
- If actual_weight > 130% of IBW → Use Adjusted Body Weight
- For neonates with significant edema: Consider using dry weight or IBW

## Interpretation
- **Actual Weight**: The standard dosing weight for most neonates. Preferred when weight is appropriate for length/gestational age.
- **IBW (WHO weight-for-length)**: The expected median weight for a patient of this length and gender. Used as reference to assess appropriateness of actual weight.
- **AdjBW**: A compromise for patients whose actual weight significantly exceeds IBW, accounting for the fact that not all excess weight is metabolically active.
- **Neonatal specific**: In neonates, actual weight is almost always used for dosing unless there is documented edema or weight >130% of expected. Preterm neonates' weights are typically appropriate for their gestational age.

## References
1. WHO Child Growth Standards: Length/height-for-age, weight-for-age, weight-for-length, weight-for-height and body mass index-for-age. WHO, 2006.
2. Fenton TR, Kim JH. A systematic review and meta-analysis to revise the Fenton growth chart for preterm infants. BMC Pediatrics. 2013;13:59.
3. Anderson BJ, Holford NHG. Getting the dose right for newborns and infants: Size matters for opioids too. J Paediatr Child Health. 2019;55(7):773-777.

## How to Run
bash
python "Ideal Body Weight Pediatric/scripts/main.py" --patient_id <PATIENT_ID>