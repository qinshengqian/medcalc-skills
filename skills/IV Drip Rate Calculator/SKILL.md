---
name: IV Drip Rate Calculator
description: Calculates IV infusion pump rate (mL/hr) for weight-based medication dosing (e.g., vasopressors), gravity drip rates (drops/min) for fluid administration including sodium correction (hypo- and hypernatremia) with maintenance fluids, D10W/D5W free water tracking, GIR verification, correction limit safety checks, and MTP resuscitation drip rates (NaHCO3 and FFP) with configurable drop factors
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR system
outputs:
  - name: infusion_rate_ml_hr
    type: float
    description: IV pump infusion rate in mL per hour for weight-based medications
  - name: dose_mcg_kg_min
    type: float
    description: Prescribed weight-based dose in mcg/kg/min
  - name: concentration_mcg_ml
    type: float
    description: Medication concentration in mcg/mL
  - name: dose_mcg_min
    type: float
    description: Absolute dose in mcg/min
  - name: maintenance_rate_ml_hr
    type: float
    description: Maintenance fluid rate in mL/hr (Holliday-Segar method)
  - name: correction_rate_ml_hr
    type: float
    description: Sodium correction fluid infusion rate in mL/hr (3% NaCl or D5W/D10W)
  - name: total_hourly_volume_ml_hr
    type: float
    description: Total combined hourly volume (maintenance + correction) in mL/hr
  - name: drops_per_min_standard
    type: float
    description: Drops per minute using standard macro tubing (15 drops/mL)
  - name: drops_per_min_macro_20
    type: float
    description: Drops per minute using macro tubing (20 drops/mL)
  - name: drops_per_min_micro
    type: float
    description: Drops per minute using micro drip tubing (60 drops/mL)
  - name: d10w_correction_meq_hr
    type: float
    description: Sodium correction rate from D10W infusion via Adrogue-Madias (mEq/L/hr)
  - name: correction_limit_meq_hr
    type: float
    description: Maximum safe sodium correction rate (default 0.3 mEq/L/hr)
  - name: gir_mg_kg_min
    type: float
    description: Glucose infusion rate from D10W (mg/kg/min)
  - name: correction_time_hours
    type: float
    description: Estimated time to reach target Na+ at current correction rate (hours)
---

# IV Drip Rate Calculator

## Description
Calculates IV infusion rates for both pump-delivered weight-based medications (e.g., vasopressors like norepinephrine) and gravity drip fluid administration. For vasopressor infusions, it converts a weight-based dose (mcg/kg/min) into a programmable pump rate (mL/hr). For gravity infusions, it calculates maintenance fluids (Holliday-Segar), sodium correction rates (Adrogue-Madias for both hypo- and hypernatremia), and converts the total combined volume to drops per minute. Also calculates gravity drip rates for specific medication infusions including fomepizole (Antizol) loading and maintenance doses, vancomycin, and saline boluses.

## Clinical Use Case
Used in three primary scenarios:

### Scenario A: Vasopressor/Weight-Based Medication Infusion
When a critically ill patient requires a weight-based medication (e.g., norepinephrine for septic shock), this calculator:
1. Retrieves the ordered dose (mcg/kg/min) from the EHR
2. Retrieves patient weight
3. Determines the medication concentration from the IV bag composition
4. Converts the weight-based dose to an IV pump rate in mL/hr

This is essential at the bedside when titrating vasopressors to hemodynamic targets (e.g., MAP ≥65 mmHg in septic shock).

### Scenario B: Gravity Drip Fluid Administration with Sodium Correction
When a patient requires IV fluids via gravity drip (no pump), this calculator:
1. Calculates maintenance fluid rate using Holliday-Segar method
2. For hyponatremia: determines 3% NaCl correction rate using Adrogue-Madias formula
3. For hypernatremia: determines D5W correction rate using Adrogue-Madias formula
4. Sums maintenance + correction for total hourly volume
5. Converts total hourly volume to drops per minute for gravity administration

### Scenario C: MTP Resuscitation Gravity Drip Rates
During massive transfusion protocol activation, when infusion pumps are unavailable and gravity drips must be used for resuscitation fluids:
1. Calculates sodium bicarbonate drip rate based on bicarbonate deficit (50% initial dose)
2. Calculates FFP drip rate for balanced resuscitation
3. Converts both to drops per minute using the available drip set (e.g., 10 gtt/mL)
4. Provides 15-second verification counts for bedside confirmation

This is critical in the OR or trauma bay when rapid gravity-drip administration of bicarbonate and plasma is needed simultaneously on separate lines.

## Calculation Steps

### For Weight-Based Medication Infusions (Vasopressors)

#### Step 1: Extract Medication Parameters
- Dose: ordered mcg/kg/min
- Weight: patient weight in kg
- Bag concentration: total drug (mg) / total volume (mL) → convert to mcg/mL

#### Step 2: Calculate Absolute Dose
Dose (mcg/min) = Dose (mcg/kg/min) × Weight (kg)

#### Step 3: Calculate Hourly Dose
Dose (mcg/hr) = Dose (mcg/min) × 60 min/hr

#### Step 4: Calculate Infusion Rate
Rate (mL/hr) = Dose (mcg/hr) ÷ Concentration (mcg/mL)

### For Gravity Drip Infusions with Sodium Correction

#### Step 1: Corrected Sodium (Katz Formula)
Corrected Na⁺ = Initial (earliest) Na⁺ + 1.6 × (Glucose - 100) / 100 (if glucose > 100)

**Important**: Apply the Katz glucose correction only to the initial/first sodium measurement, NOT the repeat sodium. When a patient has both initial and repeat sodium values, the repeat sodium already reflects the glucose effect redistribution. Applying the correction to the repeat value double-corrects and overestimates the true sodium. If only one sodium value is available, apply Katz correction to that value.

#### Step 2: Total Body Water & Maintenance Fluids
- TBW = Weight × TBW coefficient (0.5 for elderly males, 0.45 for elderly females, 0.6 for young males, 0.5 for young females)
- Maintenance rate (Holliday-Segar): 100 mL/kg for first 10 kg + 50 mL/kg for next 10 kg + 20 mL/kg for remaining kg

#### Step 3: Sodium Correction Rate (Adrogue-Madias)
For Hyponatremia (Na⁺ < 135):
- ΔNa⁺ per liter 3% NaCl = (513 - measured Na⁺) / (TBW + 1)
- Rate for safe correction (~0.3 mEq/L/hr rise) = (0.3 / ΔNa⁺) × 1000 mL/hr

For Hypernatremia (Na⁺ > 145):
- ΔNa⁺ per liter D5W = (0 - measured Na⁺) / (TBW + 1)
- Volume for 10 mEq/L reduction over 24h

#### Step 4: IV Drip Rate
Drops/min = (Total hourly volume in mL/hr × Drop Factor) / 60
- Standard macro tubing: 15 drops/mL
- Alternative macro tubing: 20 drops/mL
- Micro drip tubing: 60 drops/mL

### For MTP Resuscitation Gravity Drip Rates

#### Step 1: Sodium Bicarbonate Volume
- Bicarbonate deficit = 0.5 × Weight (kg) × (Target HCO₃⁻ - Current HCO₃⁻)
- Initial dose = 50% of deficit (conservative approach in hemorrhagic shock)
- Volume (mL) = Initial dose (mEq) × 1 mL/mEq (8.4% NaHCO₃ concentration)

#### Step 2: Bicarbonate Drip Rate
- Rate (mL/hr) = Volume (mL) ÷ Infusion time (hr)
- Drops/min = (Rate × Drop factor) ÷ 60

#### Step 3: FFP Drip Rate
- Rate (mL/hr) = FFP volume (mL) ÷ Infusion time (hr)
- Drops/min = (Rate × Drop factor) ÷ 60

#### Step 4: Bedside Verification
- Count drops for 15 seconds × 4 = drops/min
- NaHCO₃ and FFP MUST run on separate lines (incompatibility)

## Interpretation
- Vasopressor infusion rates should be titrated to hemodynamic targets (e.g., MAP ≥65 mmHg)
- Typical norepinephrine dosing range: 0.01–0.5 mcg/kg/min (doses >0.5 mcg/kg/min indicate refractory shock)
- Standard norepinephrine concentration: 4 mg/250 mL = 16 mcg/mL (or 8 mg/250 mL = 32 mcg/mL for higher doses)
- Hyponatremia: do NOT exceed 8-10 mEq/L Na⁺ rise in 24 hours (risk of osmotic demyelination)
- Hypernatremia: do NOT exceed 10 mEq/L Na⁺ reduction in 24 hours (risk of cerebral edema)
- Reduce maintenance fluids in AKI/oliguria to avoid volume overload
- Round pump rates to one decimal place for practical programming
- For gravity drips, round drops/min to nearest whole number
- Verify gravity rate by counting drops for 15 seconds and multiplying by 4

### MTP-Specific Interpretation
- NaHCO₃ at >34 drops/min (10 gtt/mL) delivers 204 mL/hr — monitor for volume overload
- FFP at 200 drops/min (10 gtt/mL) is near maximum gravity flow — consider pressure bag
- NaHCO₃ is incompatible with calcium-containing solutions (including blood products) — MUST use separate IV line
- Recheck ABG and HCO₃⁻ after initial bicarbonate dose before giving the remaining 50%
- Target HCO₃⁻ correction is partial; do not fully correct in acute hemorrhagic shock
- FFP should be thawed and ready before starting the drip; typical thaw time is 15-20 minutes

## How to Run
bash
python "IV Drip Rate Calculator/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Surviving Sepsis Campaign: International Guidelines for Management of Sepsis and Septic Shock. Crit Care Med. 2021;49(11):e1063-e1143.
- Adrogué HJ, Madias NE. Hyponatremia. N Engl J Med. 2000;342(21):1581-1589.
- Kahn T. Hypernatremia. In: Scientific American Medicine. 2015.