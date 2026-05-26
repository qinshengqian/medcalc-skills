---
name: Fomepizole Dosing
description: Calculates fomepizole (Antizol) loading dose, maintenance dosing, and dialysis-adjusted dosing for toxic alcohol ingestion (ethylene glycol, methanol) based on patient weight and dialysis status.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier for fetching weight and lab data from EHR
  - name: weight_kg
    type: float
    description: Patient weight in kilograms
  - name: on_dialysis
    type: boolean
    description: Whether the patient is currently receiving hemodialysis
outputs:
  - name: loading_dose_mg
    type: float
    description: Fomepizole loading dose in mg (15 mg/kg)
  - name: maintenance_dose_mg
    type: float
    description: Fomepizole maintenance dose in mg (10 mg/kg for first 4 doses)
  - name: maintenance_dose_escalated_mg
    type: float
    description: Escalated maintenance dose in mg (15 mg/kg after 4 doses)
  - name: dosing_schedule
    type: string
    description: Full dosing schedule description
  - name: dialysis_dosing
    type: string
    description: Dialysis-adjusted dosing recommendations
---

# Fomepizole Dosing

## Description
Fomepizole (Antizol) is an alcohol dehydrogenase inhibitor used as an antidote for confirmed or suspected toxic alcohol ingestion (ethylene glycol, methanol, diethylene glycol). It blocks the metabolism of toxic alcohols to their toxic metabolites, allowing elimination of the parent compound unchanged via the kidneys.

## Clinical Use Case
- Suspected or confirmed ethylene glycol, methanol, or diethylene glycol ingestion
- Elevated osmolar gap and/or anion gap metabolic acidosis suggestive of toxic alcohol poisoning
- Used when ethanol is contraindicated or as preferred antidotal therapy

## Calculation Steps

### Standard Dosing (No Dialysis)
1. **Loading dose**: 15 mg/kg IV over 30 minutes
2. **Maintenance dose (doses 1-4)**: 10 mg/kg IV every 12 hours
3. **Maintenance dose (dose 5+)**: 15 mg/kg IV every 12 hours (dose escalation due to auto-induction of fomepizole metabolism)
4. Continue until toxic alcohol levels are undetectable AND patient is asymptomatic with normal pH and no renal dysfunction

### Hemodialysis Dosing Adjustments
Fomepizole is dialyzable. During hemodialysis:
- **During dialysis**: Administer every 4 hours
- **At initiation of dialysis**:
  - If <6 hours since last dose: do NOT give additional dose
  - If 6-12 hours since last dose: give next scheduled dose
  - If >12 hours since last dose: give loading dose (15 mg/kg)
- **After discontinuation of dialysis**:
  - If <1 hour since last dose: no additional dose needed
  - If 1-3 hours since last dose: give next scheduled dose
  - If >3 hours since last dose: give loading dose (15 mg/kg)

### Dose Calculation
- All doses: concentration = 1 g/10 mL (100 mg/mL)
- Maximum infusion rate: over 30 minutes

## Interpretation
- Fomepizole is generally well-tolerated with few side effects
- Treatment should not be delayed for confirmatory toxic alcohol levels when clinical suspicion is high
- Target toxic alcohol level <20 mg/dL before discontinuing
- Monitor: toxic alcohol levels, anion gap, pH, renal function, and fomepizole levels if available

## References
- Antizol (fomepizole) prescribing information
- ACOVE Clinical Practice Guideline
- Barceloux DG et al. American Academy of Clinical Toxicology Practice Guidelines on the Treatment of Ethylene Glycol Poisoning. J Toxicol Clin Toxicol. 1999;37(5):537-560.
- Barceloux DG et al. American Academy of Clinical Toxicology Practice Guidelines on the Treatment of Methanol Poisoning. J Toxicol Clin Toxicol. 2002;40(4):415-446.

## How to Run
bash
python "Fomepizole Dosing/scripts/main.py" --patient_id <PATIENT_ID>
