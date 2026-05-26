---
name: Sodium Correction Rate in Hyponatremia and Hypernatremia
description: Calculates safe sodium correction rates using Adrogue-Madias formula with glucose-aware dynamic trajectory modeling and Hillier correction for hyperglycemia
inputs:
  - name: patient_id
    type: string
    description: Patient identifier for EHR data lookup
  - name: weight_kg
    type: float
    description: Patient weight in kilograms (overrides EHR)
  - name: current_sodium
    type: float
    description: Current measured serum sodium in mEq/L (overrides EHR)
  - name: target_sodium_24h
    type: float
    description: Target sodium change per 24 hours (default 8 mEq/L for hyponatremia, 10 for hypernatremia)
  - name: age_years
    type: float
    description: Patient age in years (used to determine TBW fraction)
  - name: potassium
    type: float
    description: Serum potassium in mEq/L (default auto or 4.0)
outputs:
  - name: total_body_water
    type: float
    description: Total body water in liters
  - name: corrected_sodium
    type: float
    description: Sodium corrected for hyperglycemia (both Katz and Hillier)
  - name: glucose_mediated_na_rise
    type: float
    description: Projected Na+ rise from glucose normalization alone
  - name: delta_na_per_liter
    type: object
    description: Change in serum sodium per liter of various infusates via Adrogue-Madias
  - name: trajectory_24h
    type: object
    description: 24-hour projected Na+ trajectory combining glucose and fluid effects
  - name: free_water_deficit
    type: float
    description: Free water deficit in liters (for hypernatremia)
  - name: recommended_correction_rate
    type: string
    description: Recommended fluid type, rate, and phased protocol
  - name: correction_period_hours
    type: float
    description: Estimated time to safely correct sodium to target
---

# Sodium Correction Rate in Hyponatremia and Hypernatremia

## Description
Calculates the safe rate of sodium correction for both hyponatremia and hypernatremia using the Adrogue-Madias formula, enhanced with glucose-aware dynamic trajectory modeling. When hyperglycemia is present, uses both Katz (1.6/100) and Hillier (2.4/100) correction factors, automatically selecting Hillier for glucose >400 mg/dL. Generates 24-hour trajectory projections combining the effects of insulin-mediated glucose reduction and IV fluid administration to prevent overcorrection.

## Clinical Use Case
Used when a patient presents with significant dysnatremia (hypo- or hypernatremia), especially in the setting of hyperglycemia (HHS, DKA), where the clinician needs to determine:
- Whether hyponatremia is real or partially pseudohyponatremia from glucose
- How quickly to correct the sodium abnormality accounting for glucose effects
- What fluid tonicity to use to counterbalance glucose-mediated Na+ rise
- How much free water is needed (hypernatremia) or how much saline is needed (hyponatremia)
- The risk of osmotic demyelination from overcorrection

## Calculation Steps

### Step 1: Determine Total Body Water (TBW)
- Children < 1 year: TBW fraction = 0.7
- Children 1-12 years: TBW fraction = 0.6
- Adult males (<65): TBW fraction = 0.6
- Adult females/elderly males (>=65): TBW fraction = 0.5
- Elderly females (>=65): TBW fraction = 0.45

TBW (L) = Weight (kg) x TBW fraction

### Step 2: Correct Sodium for Hyperglycemia
Katz correction: Corrected Na = Measured Na + 1.6 x (Glucose - 100) / 100
Hillier correction: Corrected Na = Measured Na + 2.4 x (Glucose - 100) / 100
- Auto-selects Hillier for glucose >400 mg/dL (more accurate at extreme hyperglycemia)
- Uses corrected Na+ for all subsequent clinical decisions

### Step 3: Project Glucose-Mediated Na+ Rise
As insulin lowers glucose, Na+ rises independently of IV fluids:
- For every 100 mg/dL decrease in glucose, Na+ rises by correction factor (1.6 or 2.4)
- This is often the DOMINANT driver of Na+ change
- Fluid selection must COUNTERBALANCE, not amplify this effect

### Step 4: Free Water Deficit (Hypernatremia)
FWD (L) = TBW x [(Current Na / Target Na) - 1]
- Target Na for initial calculation: 145 mEq/L

### Step 5: Adrogue-Madias Formula
Change in serum Na per liter of infusate:
DeltaNa = (Na_infusate + K_infusate - Na_serum) / (TBW + 1)

Common infusate Na+K concentrations:
- D5W: 0 mEq/L
- 0.45% NaCl: 77 mEq/L (KEY: lowers Na+ when corrected Na+ >77, counterbalancing glucose)
- 0.9% NaCl: 154 mEq/L
- 3% NaCl: 513 mEq/L
- Lactated Ringer's: 130 mEq/L + 4 K

### Step 6: Safe Correction Rate
- **Hypernatremia**: Maximum 10-12 mEq/L decrease per 24 hours (0.5 mEq/L/hr)
- **Hyponatremia (chronic)**: Maximum 8-10 mEq/L increase per 24 hours
- **Hyponatremia (severe/symptomatic)**: Initial 4-6 mEq/L over 4-6 hours, then limit to 8-10 mEq/L/24h
- **With hyperglycemia**: Total Na+ rise = glucose-mediated + fluid-mediated; both must be accounted for

### Step 7: Dynamic 24-Hour Trajectory Model
Combines projected glucose drop (typical 50-75 mg/dL/hr with insulin) with Adrogue-Madias fluid effect to project Na+ at 2-hour intervals. Flags hours where correction exceeds safe limits.

## Interpretation
- **Hypernatremia**: Overly rapid correction (>12 mEq/L/24h) risks cerebral edema. Use hypotonic fluids and monitor sodium every 2-4 hours.
- **Hyponatremia without hyperglycemia**: Overly rapid correction (>10-12 mEq/L/24h) risks osmotic demyelination syndrome. Use hypertonic saline for severe symptoms, then isotonic.
- **Hyponatremia with hyperglycemia**: Glucose normalization independently raises Na+. Use 0.45% NaCl (which slightly LOWERS Na+ when corrected Na+ >77) to counterbalance. Avoid 0.9% NaCl and 3% NaCl which amplify overcorrection risk.
- **If Na+ rises >12 mEq/L/24h**: URGENT - start D5W at 3 mL/kg/hr + DDAVP 1-2 mcg IV to re-lower

## References
1. Adrogue HJ, Madias NE. Hyponatremia. N Engl J Med. 2000;342(21):1581-1589.
2. Adrogue HJ, Madias NE. Hypernatremia. N Engl J Med. 2000;342(20):1493-1499.
3. Hillier TA, Abbott RD, Barrett EJ. Hyponatremia: evaluating the correction factor for hyperglycemia. Am J Med. 1999;106(4):399-403.
4. Katz MA. Hyperglycemia-induced hyponatremia. N Engl J Med. 1973;289(16):843-844.
5. Holliday MA, Segar WE. The maintenance need for water in parenteral fluid therapy. Pediatrics. 1957;19(5):823-832.

## How to Run
bash
python "Sodium Correction Rate in Hyponatremia and Hypernatremia/scripts/main.py" --patient_id <PATIENT_ID>


Optional arguments:
bash
--sodium <VALUE>          # Override measured sodium (mEq/L)
--weight_kg <VALUE>       # Override weight (kg)
--target_correction_24h <VALUE>  # Target Na change per 24h (default: 8)
--potassium <VALUE>       # Override potassium (mEq/L)
--age_years <VALUE>       # Override age (years)
