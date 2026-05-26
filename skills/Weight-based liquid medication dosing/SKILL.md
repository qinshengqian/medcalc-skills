---
name: Weight-based liquid medication dosing
description: Calculates weight-based dosing for IV vasopressors (norepinephrine), IV NAC, fomepizole (Antizol) for toxic alcohol poisoning, oral antipyretics with dilution/volume guidance, infusion rate calculations, titration recommendations, vancomycin reconstitution/dilution for neonatal/pediatric IV infusion, and pediatric dehydration/diarrhea medication dosing (KCl, IV fluids, ORS, zinc).
inputs:
  - name: patient_id
    type: string
    description: Patient identifier to fetch weight, height, medication orders, and demographics from EHR
outputs:
  - name: current_dose_mcg_kg_min
    type: float
    description: Current norepinephrine dose in mcg/kg/min
  - name: current_abs_dose_mcg_min
    type: float
    description: Current absolute norepinephrine dose in mcg/min
  - name: current_infusion_rate_ml_hr
    type: float
    description: Current infusion rate in mL/hr based on concentration
  - name: target_dose_range_mcg_kg_min
    type: string
    description: Recommended dose range to achieve MAP target
  - name: target_dose_mcg_min
    type: float
    description: Target absolute dose in mcg/min at recommended weight-based dose
  - name: target_infusion_rate_ml_hr
    type: float
    description: Target infusion rate in mL/hr
  - name: fomepizole_loading_dose_mg
    type: float
    description: Fomepizole loading dose in mg (15 mg/kg)
  - name: fomepizole_loading_dose_ml
    type: float
    description: Fomepizole loading dose volume in mL
  - name: fomepizole_maintenance_dose_mg
    type: float
    description: Fomepizole maintenance dose in mg (10 mg/kg)
  - name: fomepizole_maintenance_dose_ml
    type: float
    description: Fomepizole maintenance dose volume in mL
  - name: kcl_dose_meq_per_dose
    type: float
    description: KCl dose per administration in mEq
  - name: kcl_volume_ml_per_dose
    type: float
    description: KCl volume per dose in mL
  - name: kcl_weight_based_meq_kg_day
    type: float
    description: KCl daily weight-based dose in mEq/kg/day
  - name: iv_fluid_rate_ml_hr
    type: float
    description: IV fluid infusion rate in mL/hr
  - name: iv_fluid_daily_volume_ml
    type: float
    description: IV fluid daily volume in mL
  - name: iv_fluid_weight_based_ml_kg_day
    type: float
    description: IV fluid weight-based rate in mL/kg/day
  - name: vancomycin_dose_mg
    type: float
    description: Vancomycin dose in mg (15 mg/kg x weight)
  - name: vancomycin_draw_volume_ml
    type: float
    description: Volume in mL to draw from reconstituted vial
  - name: vancomycin_total_volume_peripheral_ml
    type: float
    description: Total infusion volume in mL at 5 mg/mL (peripheral line)
  - name: vancomycin_diluent_peripheral_ml
    type: float
    description: D5W/NS diluent volume in mL for peripheral line
  - name: vancomycin_rate_peripheral_ml_hr
    type: float
    description: Infusion rate in mL/hr for peripheral line over 60 min
  - name: vancomycin_total_volume_central_ml
    type: float
    description: Total infusion volume in mL at 10 mg/mL (central line)
  - name: vancomycin_diluent_central_ml
    type: float
    description: D5W/NS diluent volume in mL for central line
  - name: vancomycin_rate_central_ml_hr
    type: float
    description: Infusion rate in mL/hr for central line over 60 min
---

# Weight-based Liquid Medication Dosing

## Description
This calculator converts weight-based medication dosing targets into specific dose rates and infusion rates. It supports three primary pathways:

### Pathway 1: Norepinephrine Weight-based Dosing (Vasopressor)
1. Norepinephrine weight-based dosing (mcg/kg/min) with infusion rate conversion
2. Dose titration guidance for septic shock MAP targets (≥65 mm Hg)
3. Concentration-based infusion rate calculations (mcg/min → mL/hr)
4. Current vs. target dose comparison with recommended adjustments
5. Quick reference table of common doses to infusion rates

### Pathway 2: IV NAC / Pediatric Antipyretic Dosing
1. IV NAC 3-bag protocol dosing (150/50/100 mg/kg) with volume calculations
2. D5W dilution guidance for neonatal IV infusions
3. Oral acetaminophen and ibuprofen weight-based dosing

### Pathway 3: Fomepizole (Antizol) for Toxic Alcohol Poisoning
1. Loading dose: 15 mg/kg IV over 30 minutes
2. Maintenance dose: 10 mg/kg IV every 12 hours × 4 doses
3. Escalated maintenance: 15 mg/kg IV q12h if EG >20 mg/dL after 48h
4. Volume calculations based on premixed solution concentration (10 mg/mL)
5. Dose adjustment guidance during hemodialysis/CRRT

### Pathway 4: Vancomycin Reconstitution and Dilution (Neonatal/Pediatric)
1. Standard dose: 15 mg/kg IV every 12 hours (adjusted for renal function)
2. Reconstitution: 500 mg vial + 10 mL SWFI → 50 mg/mL
3. Volume to draw: dose_mg / 50 mg/mL
4. Peripheral line dilution: final concentration ≤5 mg/mL in D5W or NS
5. Central line dilution: final concentration ≤10 mg/mL in D5W or NS
6. Infuse over 60 minutes (max rate ≤10 mg/min)
7. Fluid load calculation (mL/kg) for neonatal volume management
8. Red Man Syndrome prevention guidance

### Pathway 5: Pediatric Dehydration / Diarrhea Medication Dosing
1. Oral KCl solution: weight-based dose verification (1–3 mEq/kg/day), volume per dose
2. IV fluid analysis: rate, daily volume, Na+/dextrose content, free water estimate
3. Comparison with Holliday-Segar maintenance requirements
4. Free water deficit calculation for hypernatremia correction
5. ORS transition guidance (WHO Plans C→B)
6. Pediatric antipyretic dosing (acetaminophen, ibuprofen) with volume calculations
7. Zinc supplementation per WHO recommendation (20 mg/day × 10-14 days)
8. IV KCl rate limits for safety (max 0.5 mEq/kg/hr peripheral line)

The calculator automatically selects the appropriate pathway based on active medication orders and clinical context.

## Clinical Use Case
When managing critically ill patients requiring:
- **Septic shock with vasopressor dependence**: Need precise weight-based norepinephrine dosing and titration guidance
- **Hypotension despite fluid resuscitation**: Convert weight-based targets to practical infusion pump settings
- **Vasopressor optimization**: Compare current dose to evidence-based targets for MAP ≥65 mm Hg
- **Acetaminophen toxicity requiring IV NAC**: Weight-based dosing with D5W dilution volumes
- **Toxic alcohol poisoning (ethylene glycol/methanol)**: Fomepizole loading and maintenance dosing with volume calculations and dialysis adjustment guidance

## Calculation Steps

### Norepinephrine Weight-based Dosing
1. **Retrieve patient data**: weight from vital_signs, norepinephrine order from order_inpatient
2. **Determine dosing weight**: Use actual body weight (unless edema noted, then use IBW)
3. **Identify current order**: dose rate (mcg/kg/min), concentration (mcg/mL), MAP target
4. **Calculate current absolute dose**: dose_mcg_kg_min × weight_kg = mcg/min
5. **Calculate current infusion rate**: mcg/min ÷ concentration_mcg_mL × 60 = mL/hr
6. **Determine target dose range** for MAP ≥65 mm Hg:
   - Starting/low dose: 0.01-0.05 mcg/kg/min
   - Moderate dose: 0.05-0.2 mcg/kg/min
   - High dose: 0.2-0.5 mcg/kg/min
   - Very high dose: 0.5-1.0 mcg/kg/min
   - Max dose: up to 3.0 mcg/kg/min (refractory shock)
7. **Calculate target absolute dose and infusion rate** for recommended range
8. **Provide titration recommendation** based on current MAP and dose

### IV NAC Protocol
1. **Retrieve patient data**: weight, height, labs, demographics from EHR
2. **Determine dosing weight**: Use actual weight for neonates
3. **Calculate NAC loading dose**: 150 mg/kg × weight = dose in mg
4. **Calculate NAC second infusion**: 50 mg/kg × weight = dose in mg
5. **Calculate NAC third infusion**: 100 mg/kg × weight = dose in mg
6. **Convert each dose to stock volume**: dose_mg / 200 mg/mL = volume to draw up
7. **Calculate D5W dilution** for each bag
8. **Calculate total IV fluid volume** from NAC infusions

### Fomepizole (Antizol) Protocol for Toxic Alcohol Poisoning
1. **Retrieve patient data**: weight from vital_signs, fomepizole order from order_inpatient
2. **Determine dosing weight**: Use actual body weight (80 kg for this patient)
3. **Calculate loading dose**: 15 mg/kg × weight = dose in mg
4. **Calculate loading dose volume**: dose_mg / concentration_mg_mL = mL (default 10 mg/mL premix)
5. **Calculate maintenance dose**: 10 mg/kg × weight = dose in mg
6. **Calculate maintenance dose volume**: dose_mg / concentration_mg_mL = mL
7. **Calculate escalated maintenance dose**: 15 mg/kg × weight (for EG >20 mg/dL after 48h)
8. **Calculate total 48-hour supply**: loading + (maintenance × 4 doses)
9. **Provide dialysis dose adjustment guidance** (dose q4h during HD/CRRT)

## Interpretation
- **Norepinephrine dosing in septic shock**:
  - First-line vasopressor per Surviving Sepsis Campaign
  - Target MAP ≥65 mm Hg for adequate organ perfusion
  - Starting dose: 0.01-0.05 mcg/kg/min, titrate by 0.02-0.05 mcg/kg/min every 5-15 min
  - Typical effective dose: 0.05-0.4 mcg/kg/min
  - Doses >0.5 mcg/kg/min: consider adding vasopressin (0.03-0.04 U/min)
  - Doses >1.0 mcg/kg/min: high risk of digital/visceral ischemia
  - Weight-based dosing ensures consistent exposure across body sizes
- **Infusion rate calculation**:
  - Standard concentration: 4 mg/250 mL NS = 16 mcg/mL
  - Infusion rate (mL/hr) = (dose_mcg_kg_min × weight_kg × 60) / concentration_mcg_mL
  - Always verify pump settings against calculated rate
- **Fomepizole dosing for toxic alcohol poisoning**:
  - Loading dose: 15 mg/kg IV over 30 minutes — gives immediate ADH inhibition
  - Maintenance dose: 10 mg/kg IV every 12 hours for 4 doses (48h total)
  - Escalated dose: 15 mg/kg IV q12h if EG >20 mg/dL after 48 hours
  - Premixed solution: 1000 mg/100 mL = 10 mg/mL
  - Fomepizole IS dialyzable: dose q4h during hemodialysis
  - After HD: give next dose, then resume q12h schedule
  - CRRT: may require accelerated dosing similar to intermittent HD
  - Continue until EG level <20 mg/dL AND metabolic acidosis resolved
  - Monitor: EG level, ABG, anion gap, osmolar gap q4-6h
- **Safety considerations**:
  - Central line required for concentrations >8 mcg/mL
  - Extravasation risk: monitor IV site closely
  - Tachyarrhythmias at higher doses
  - Mesenteric/digital ischemia at very high doses

## References
- Surviving Sepsis Campaign 2021 Guidelines
- Hollenberg SM et al. Crit Care Med 2004; 32(4 Suppl):S1-S8
- Annane D et al. N Engl J Med 2010; 362:779-789
- De Backer D et al. N Engl J Med 2010; 362:779-789
- IV NAC (Acetadote) Prescribing Information
- Fomepizole (Antizol) Prescribing Information
- Barceloux DG et al. J Toxicol Clin Toxicol 1999; 37:537-560 (Ethylene Glycol Guidelines)
- Brent J et al. N Engl J Med 1999; 340:832-838 (Fomepizole for toxic alcohol poisoning)

## How to Run
bash
python "Weight-based liquid medication dosing/scripts/main.py" --patient_id <PATIENT_ID>
