---
name: CRRT Dosing Calculator
description: Calculates CRRT effluent delivery rate, dialysate sodium alignment, net fluid removal strategy, vancomycin dosing adjustments, carboplatin AUC dosing, toxic alcohol clearance kinetics, and fomepizole dosing adjustments for patients requiring continuous renal replacement therapy.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR database
outputs:
  - name: effluent_rate_prescribed
    type: float
    description: Prescribed effluent delivery rate in mL/kg/h
  - name: effluent_rate_delivered
    type: float
    description: Estimated delivered effluent rate in mL/kg/h (accounting for ~15% downtime)
  - name: total_effluent_volume_ml_per_h
    type: float
    description: Total effluent volume in mL/h
  - name: net_fluid_removal_rate_ml_per_h
    type: float
    description: Recommended net fluid removal rate in mL/h
  - name: estimated_hours_to_euvolemia
    type: float
    description: Estimated hours to achieve euvolemia at recommended removal rate
  - name: fluid_overload_ml
    type: float
    description: Estimated fluid overload in mL
  - name: crrt_mode
    type: string
    description: Recommended CRRT mode
  - name: corrected_sodium
    type: float
    description: Glucose-corrected sodium in mEq/L
  - name: recommended_dialysate_na
    type: float
    description: Recommended dialysate sodium concentration in mEq/L
  - name: vancomycin_crrt_clearance_ml_min
    type: float
    description: Estimated CRRT clearance of vancomycin in mL/min
  - name: vancomycin_maintenance_dose
    type: string
    description: Recommended vancomycin maintenance dose and interval during CRRT
  - name: carboplatin_dose_mg
    type: float
    description: Calculated carboplatin dose in mg using conservative CRRT-only clearance
  - name: crrt_clearance_ml_min
    type: float
    description: Estimated CRRT clearance of toxic alcohol in mL/min
  - name: eg_half_life_crrt_hours
    type: float
    description: Estimated ethylene glycol half-life on CRRT in hours
  - name: hours_to_safe_level_crrt
    type: float
    description: Estimated hours to reduce ethylene glycol to safe threshold on CRRT
  - name: fomepizole_crrt_dosing
    type: string
    description: Calculates CRRT effluent delivery rate, hyponatremia-safe dialysate sodium alignment, net fluid removal strategy, vancomycin dosing adjustments, carboplatin AUC dosing, toxic alcohol clearance kinetics, and fomepizole dosing adjustments for patients requiring continuous renal replacement therapy.
---

# CRRT Dosing Calculator

## Description
Calculates appropriate CRRT dosing parameters including effluent delivery rate for solute clearance, dialysate sodium alignment with corrected serum sodium, net fluid removal strategy, vancomycin dosing adjustments during CRRT, carboplatin AUC-based dosing on CRRT, toxic alcohol clearance kinetics, and fomepizole dosing adjustments during CRRT based on patient weight, fluid overload, hemodynamic status, renal function, and diagnostic context.

## Clinical Use Case
Used when initiating or adjusting continuous renal replacement therapy (CRRT) in critically ill patients with acute kidney injury and/or significant fluid overload. Especially relevant for:
- Oncology patients with AKI requiring vancomycin and carboplatin dosing guidance on CRRT
- Toxic alcohol poisoning requiring both renal support and toxin clearance
- General AKI with fluid overload requiring CRRT management

Helps determine:
- Effluent delivery rate for adequate solute clearance per KDIGO guidelines
- Dialysate sodium concentration aligned with corrected serum sodium
- Safe net fluid removal rate considering hemodynamic stability
- Estimated time to achieve euvolemia
- CRRT mode selection based on clinical context
- Vancomycin clearance and dosing during CRRT (loading, maintenance, monitoring)
- Carboplatin AUC dosing using Calvert formula with CRRT-adjusted GFR
- Ethylene glycol clearance kinetics and time to safe threshold on CRRT
- Fomepizole dosing adjustments during CRRT vs intermittent hemodialysis

## Calculation Steps

### 1. Sodium Correction for Hyperglycemia
- **Corrected Na+** = Measured Na+ + 1.6 × ((Glucose - 100) / 100)
- Essential when glucose > 100 mg/dL to determine true natremic state
- Guides dialysate sodium prescription to avoid rapid tonicity shifts

### 2. Effluent Delivery Rate (Solute Clearance)
- **KDIGO recommendation**: 20-25 mL/kg/h *delivered* dose
- Account for ~15% downtime (filter changes, circuit issues)
- **Prescribed dose** = Delivered dose / 0.85
- Standard: Prescribe 25-30 mL/kg/h to achieve delivered 20-25 mL/kg/h
- Severity factors (sepsis, severe AKI, hypernatremia, HHS, oliguria, hemodynamic instability) shift target to upper KDIGO range (25 mL/kg/h delivered)
- For toxic alcohol poisoning: always target upper KDIGO range (25 mL/kg/h delivered) for maximal toxin clearance

### 3. Net Fluid Removal Rate
- Based on hemodynamic stability (including sepsis-adjusted classification) and degree of fluid overload
- **Unstable** (MAP <55, high-dose vasopressors): 50 mL/h (max 100 mL/h)
- **Moderately Unstable** (MAP 55-75 with sepsis, or low-dose vasopressors): 100 mL/h (max 200 mL/h)
- **Stable** (MAP ≥65, no vasopressors, no sepsis): 200 mL/h (max 300 mL/h)

### 4. Fluid Overload Assessment
- Fluid overload (mL) = Cumulative intake - Cumulative output
- Net fluid to remove = Gross positive balance - Insensible losses (500 mL/day)
- % Fluid overload = (Fluid overload / Baseline weight) × 100
- >10% fluid overload associated with increased mortality

### 5. Time to Euvolemia
- Estimated hours = Fluid overload (mL) / Net removal rate (mL/h)

### 6. CRRT Mode Selection
- **CVVH**: Predominant convection - good for middle molecule clearance
- **CVVHD**: Predominant diffusion - good for small molecule clearance
- **CVVHDF**: Combined convection and diffusion - broadest clearance (preferred in toxic alcohol + septic AKI)

### 7. Dialysate Sodium Alignment
- If corrected Na+ > 150 mEq/L: Set dialysate Na+ ≈ corrected serum Na+ to avoid rapid tonicity shifts
- Lower dialysate Na+ gradually by 4-6 mEq/L/day toward normonatremia (max 10 mEq/L/day)
- If corrected Na+ ≤ 150 mEq/L: Standard dialysate Na+ 140 mEq/L

### 8. Vancomycin Dosing During CRRT
- **Vancomycin** (MW 1449 Da, Vd 0.7 L/kg, ~55% protein binding)
- **Saturation coefficients**: CVVH S≈0.80, CVVHD S≈0.75, CVVHDF S≈0.80
- **CRRT clearance** = effluent rate × S (typically 25-35 mL/min)
- **Residual renal clearance** estimated conservatively if oliguric
- **Loading dose**: 25-30 mg/kg IV for serious infections (if not recently loaded)
- **Maintenance**: Calculated based on CRRT + residual clearance targeting trough 15-20 mcg/mL
- **Monitoring**: First trough before 4th dose; recheck after any CRRT flow rate change
- **Key principle**: In AKI with declining function, use conservative clearance estimate

### 9. Carboplatin AUC Dosing During CRRT
- **Carboplatin** (MW 371 Da, ~70% renally excreted, minimal protein binding)
- **Saturation coefficients**: CVVH S≈0.90, CVVHD S≈0.85, CVVHDF S≈0.90
- **Calvert formula**: Dose (mg) = AUC × (GFR + 25)
- On CRRT, replace GFR with CRRT clearance (conservative) or CRRT + residual (full)
- **Use lower/conservative clearance estimate** to avoid overdosing
- **Timing considerations**: If given during CRRT, 70-90% may be cleared by filter
  - Option 1: Hold CRRT for 2h post-infusion, then resume
  - Option 2: Administer after CRRT session
  - Option 3: Use CRRT-adjusted Calvert formula
- **Recommendation**: Strongly consider holding carboplatin until CRRT course is stable

### 10. Toxic Alcohol Clearance on CRRT
- **CRRT clearance** ≈ effluent flow rate (mL/min) for small water-soluble molecules
- Saturation coefficient (S) ≈ 1.0 for ethylene glycol
- First-order elimination: half-life = (0.693 × Vd) / CRRT_clearance

### 11. Fomepizole Dosing During CRRT
- **Loading dose**: 15 mg/kg IV (same as standard)
- **On CRRT**: 10 mg/kg q8h (shorter than standard q12h due to continuous clearance)
- **On IHD**: 10 mg/kg q4h (more aggressive due to higher clearance rate)

## Interpretation
- Effluent rate 20-25 mL/kg/h delivered is the standard of care
- Net fluid removal should be titrated to hemodynamic tolerance
- Vancomycin dosing must account for both CRRT and residual renal clearance
- Carboplatin should use conservative CRRT-only clearance in Calvert formula
- Monitor MAP, vasopressor requirements, and circuit pressures during therapy
- Reassess fluid removal goals every 6-12 hours
- Use regional citrate anticoagulation in sepsis/coagulopathy

## References
- KDIGO Clinical Practice Guideline for Acute Kidney Injury (2012)
- ADQI consensus on CRRT dosing
- RENAL Study: Higher vs standard intensity CRRT (NEJM 2009)
- Heintz BH et al: Vancomycin dosing in CRRT (Ann Pharmacother 2009)
- Choi G et al: Vancomycin dosing during CRRT (Ann Pharmacother 2009)
- Huitema ADR et al: Carboplatin dosing in CRRT (Cancer Chemother Pharmacol 2001)
- Calvert AH et al: Carboplatin dosing formula (J Clin Oncol 1989)
- Brent J: Fomepizole for ethylene glycol and methanol poisoning (NEJM 2009)

## How to Run
bash
python "CRRT Dosing Calculator/scripts/main.py" --patient_id <PATIENT_ID>