---
name: Glucose Infusion Rate (GIR)
description: Calculates the glucose infusion rate (GIR) in mg/kg/min from all dextrose-containing IV fluids and enteral nutrition sources, with age-appropriate dosing weight (adjusted BW for obese adults, actual BW for pediatric patients) and age-stratified safety limits.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
  - name: dextrose_sources
    type: list
    description: List of dextrose-containing IV fluids with concentration (g/dL) and infusion rate (mL/hr)
  - name: enteral_carb_sources
    type: list
    description: List of enteral nutrition sources with carbohydrate concentration (g/dL) and infusion rate (mL/hr)
  - name: dosing_weight_kg
    type: float
    description: Dosing weight in kg (actual BW for pediatric ≤18 yr; adjusted BW for obese adults where actual weight ≥130% IBW)
outputs:
  - name: gir_per_source
    type: list
    description: GIR contribution from each carbohydrate source in mg/kg/min
  - name: total_gir
    type: float
    description: Total glucose infusion rate in mg/kg/min
  - name: safety_assessment
    type: string
    description: Assessment of whether GIR is within safe limits for the patient's age group
---

# Glucose Infusion Rate (GIR)

## Description
Quantifies the rate at which glucose (dextrose/carbohydrate) is administered to a patient, expressed in mg/kg/min. This is critical in ICU and inpatient settings to avoid both hypoglycemia and hyperglycemia, especially in critically ill patients with metabolic derangements. Supports both adult and pediatric patients with age-appropriate safety thresholds.

## Clinical Use Case
Used in patients receiving IV dextrose-containing fluids and/or enteral/parenteral nutrition to:
- Monitor total glucose delivery
- Guide insulin infusion titration
- Ensure carbohydrate delivery does not exceed safe limits
- Adjust nutrition strategy in hyperglycemic or hyperosmolar patients
- In pediatric patients: ensure adequate glucose delivery (4-6 mg/kg/min) while avoiding osmotic diuresis from excessive rates

## Calculation Steps

### Step 1: Determine Dosing Weight
**Pediatric patients (age ≤ 18 years):**
- Use actual body weight directly (no IBW adjustment)

**Adult patients (age > 18 years):**
- Calculate IBW using Devine formula
- If actual weight < 130% IBW → use actual weight
- If actual weight ≥ 130% IBW → use Adjusted BW = IBW + 0.4 × (Actual BW - IBW)

### Step 2: Calculate GIR from Each Source
**Formula:** GIR (mg/kg/min) = (Infusion rate [mL/hr] × Concentration [g/dL] × 10) / (Dosing weight [kg] × 60)

**Dextrose IV Fluids (including Parenteral Nutrition):**
- D5W / D5NS: 5 g/dL
- D10W: 10 g/dL
- D20W: 20 g/dL
- D50W: 50 g/dL
- 3-in-1 PN bags: dextrose concentration parsed from specification field (e.g., 'Dextrose 30 g/dL')
- PN/TPN orders are automatically classified as IV dextrose sources

**Enteral Nutrition (carbohydrate component):**
- Diabetes-specific formula: approximately 8.5 g/dL carbohydrate
- Standard formula: approximately 13-17 g/dL carbohydrate
- Determine from product label when available

### Step 3: Sum Total GIR
Total GIR = Σ GIR from all sources

### Step 4: Compare Against Age-Appropriate Safe Limits
**Neonates (< 1 month):** 4-8 mg/kg/min; < 4 may be insufficient
**Infants & Children (1 month - 18 years):**
- Target: 4-6 mg/kg/min (adequate glucose delivery for basal needs)
- 6-8 mg/kg/min: acceptable in stressed/catabolic states
- > 8 mg/kg/min: risk of hyperglycemia, osmotic diuresis
- > 10 mg/kg/min: excessive; high risk of hyperglycemia

**Critically ill adults (ASPEN/ESPEN):** Generally target ≤ 4 mg/kg/min
**Stress hyperglycemia/hyperosmolar state:** Consider more conservative limit of ≤ 2-3 mg/kg/min

## Interpretation (Pediatric)
| GIR Range | Interpretation |
|-----------|---------------|
| < 3 mg/kg/min | Insufficient; risk of hypoglycemia, catabolism |
| 3-4 mg/kg/min | Low; may need supplementation in stressed children |
| 4-6 mg/kg/min | Adequate; ideal for most pediatric inpatients |
| 6-8 mg/kg/min | Moderate-high; acceptable in catabolic/stressed states |
| 8-10 mg/kg/min | High; monitor glucose closely |
| > 10 mg/kg/min | Excessive; risk of hyperglycemia, osmotic diuresis |

## Interpretation (Adult)
| GIR Range | Interpretation |
|-----------|---------------|
| < 1 mg/kg/min | Minimal glucose delivery; may need supplementation |
| 1-2 mg/kg/min | Low-moderate; generally safe in hyperglycemic ICU patients |
| 2-4 mg/kg/min | Moderate; acceptable for most critically ill patients |
| 4-5 mg/kg/min | Upper limit; monitor glucose closely |
| > 5 mg/kg/min | Excessive; risk of hyperglycemia, hepatic lipogenesis, excess CO2 |

## References
- McClave SA, et al. ASPEN-SCCM Clinical Guidelines: Nutrition Therapy in the Adult Critically Ill Patient. JPEN 2016.
- Singer P, et al. ESPEN Guideline on Clinical Nutrition in the ICU. Clin Nutr 2019.
- MDCalc Glucose Infusion Rate Calculator (mdcalc.com)
- Holliday MA, Segar WE. The maintenance need for water in parenteral fluid therapy. Pediatrics 1957.
- AAP Committee on Nutrition. Pediatric Nutrition Handbook, 8th ed. 2020.

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>
python scripts/main.py --patient_id <PATIENT_ID> --iv_rates '{"D20W": 60}'
python scripts/main.py --patient_id <PATIENT_ID> --iv_rates '{"D5NS": 61.4}' --en_rates '{"enteral": 50}'


### Arguments
- `--patient_id` (required): Patient ID in the EHR system
- `--iv_rates` (optional): JSON dict mapping dextrose order name patterns to infusion rates (mL/hr). Use when infusion rate is not stored in the EHR once_dose/quantity fields. Example: `'{"D20W": 60}'`
- `--en_rates` (optional): JSON dict mapping enteral nutrition order name patterns to infusion rates (mL/hr). Example: `'{"enteral": 50}'`

The script will automatically:
1. Retrieve weight, height, age, and active orders from the EHR
2. Determine dosing weight (actual BW for pediatric ≤18 yr; adjusted BW for obese adults)
3. Identify all dextrose-containing IV fluids and enteral nutrition orders
4. Use once_dose → quantity → manual rate overrides to determine infusion rates
5. Calculate GIR from each source and total GIR
6. Provide age-appropriate safety assessment based on clinical guidelines