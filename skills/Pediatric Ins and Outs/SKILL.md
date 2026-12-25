---
name: Pediatric Ins and Outs
description: Calculates and tracks pediatric fluid balance (intake vs output) by weight and time, with clinical interpretation for resuscitation management.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier used to query EHR data
  - name: weight_kg
    type: float
    description: Patient weight in kilograms for per-kg calculations
  - name: total_intake_ml
    type: float
    description: Total fluid intake in mL from all sources (IV fluids, oral, medications, flushes)
  - name: total_output_ml
    type: float
    description: Total fluid output in mL from all sources (urine, drainage, emesis, blood loss)
  - name: urine_output_ml
    type: float
    description: Urine output in mL (if available separately)
  - name: hours_monitored
    type: float
    description: Number of hours over which fluid balance is calculated
outputs:
  - name: total_intake_ml
    type: float
    description: Total intake in mL
  - name: total_output_ml
    type: float
    description: Total output in mL
  - name: net_balance_ml
    type: float
    description: Net fluid balance in mL (intake - output)
  - name: net_balance_ml_kg
    type: float
    description: Net fluid balance in mL/kg
  - name: intake_ml_kg
    type: float
    description: Total intake in mL/kg
  - name: output_ml_kg
    type: float
    description: Total output in mL/kg
  - name: uop_ml_kg_hr
    type: float
    description: Urine output rate in mL/kg/hr (if urine output and time available)
  - name: stool_episodes
    type: integer
    description: Total number of stool episodes recorded
  - name: interpretation
    type: string
    description: Clinical interpretation of fluid balance
---

# Pediatric Ins and Outs

## Description
Calculates comprehensive fluid balance for pediatric patients, tracking all intake (IV fluids, oral fluids, medication volumes, flushes) against all output (urine, drainage, emesis, blood loss). Results are normalized to patient weight for age-appropriate assessment.

## Clinical Use Case
Essential for managing fluid resuscitation in pediatric patients, particularly those with:
- Dehydration from gastroenteritis/diarrhea (tracking ongoing stool losses against IV repletion)
- Hypernatremic dehydration (monitoring safe sodium correction pace via fluid balance)
- Shock (requiring precise fluid titration)
- Post-surgical monitoring
- Critical care settings requiring strict intake/output tracking

## Calculation Steps
1. Sum all intake sources from order_inpatient (IV fluids, medications with fluid carriers, oral intake)
2. Sum all output sources from vital_signs (urine_volume, drainage_volume, emesis_volume, output_total_volume) and anethesia_record (blood_lossed, urine_volume)
3. Track stool frequency from vital_signs (defecate_frequency) to estimate ongoing diarrheal losses
4. Calculate net balance = total intake - total output
5. Normalize all values to weight (mL/kg)
6. If time period available, calculate urine output rate (mL/kg/hr)
7. Estimate stool volume losses based on episode count and weight (~5 mL/kg per diarrheal stool)
8. Provide clinical interpretation with dehydration and hypernatremia-specific guidance

## Interpretation
- **Positive balance (net positive):** Expected during rehydration; monitor that sodium correction stays within safe limits in hypernatremia (≤10-12 mEq/L per 24 hrs)
- **Negative balance (net negative):** Fluid deficit; indicates ongoing losses (stool) outpacing intake—consider increasing fluid rate or adding replacement for measured stool losses
- **UOP < 0.5 mL/kg/hr:** Critically low—severe renal hypoperfusion; aggressive resuscitation needed
- **UOP < 1.0 mL/kg/hr:** Inadequate—insufficient renal perfusion; continue resuscitation
- **UOP 1-2 mL/kg/hr:** Adequate renal perfusion; continue current plan
- **UOP > 2 mL/kg/hr:** Generous—consider tapering or signals recovery
- **No urine output:** Concerning for inadequate perfusion; consider Foley catheter for accurate monitoring
- **Stool losses:** Replace ongoing diarrheal losses mL-for-mL with isotonic/near-isotonic solution on top of maintenance + deficit correction
- **Hypernatremia reminder:** Correct sodium no faster than 0.5 mEq/L/hr; recheck electrolytes every 2-4 hrs; watch for altered mental status suggesting too-rapid correction

## References
- APLS: The Pediatric Emergency Medicine Resource
- Pediatric Advanced Life Support (PALS) Guidelines
- WHO Guidelines for the Treatment of Diarrhoea (fluid replacement strategies)
- AAP Clinical Practice Guideline for Acute Gastroenteritis in Children
- Holliday-Segar Method for Maintenance Fluid Calculation

## How to Run
bash
python "Pediatric Ins and Outs/scripts/main.py" --patient_id <PATIENT_ID>


The script will:
1. Query the patient's weight from `vital_signs` and `anethesia_record`
2. Query all IV fluid orders from `order_inpatient` and calculate total intake
3. Query output data from `vital_signs` (urine, drainage, emesis, output_total) and `anethesia_record` (urine, blood loss)
4. Calculate net fluid balance, normalize to mL/kg, and compute urine output rate if timestamps available
5. Provide clinical interpretation with TBI-specific guidance
