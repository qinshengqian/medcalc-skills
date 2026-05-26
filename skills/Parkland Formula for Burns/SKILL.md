---
name: Parkland Formula for Burns
description: Calculates fluid resuscitation volume for burn patients using the Parkland formula (4 mL × kg × %TBSA) with time-since-injury adjustment for infusion rate.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier to look up weight from the EHR
  - name: tbsa
    type: float
    description: Total Body Surface Area burned percentage (partial-thickness and deeper, excluding first-degree burns)
  - name: hours_since_injury
    type: float
    description: Hours elapsed since the time of burn injury
outputs:
  - name: total_fluid_24h
    type: float
    description: Total fluid volume in mL for the first 24 hours
  - name: first_8h_volume
    type: float
    description: Volume in mL to be given in the first 8 hours from injury
  - name: next_16h_volume
    type: float
    description: Volume in mL to be given in the next 16 hours
  - name: fluid_already_due
    type: float
    description: Volume in mL that should have been given by the time of calculation (based on hours_since_injury)
  - name: remaining_first_8h_volume
    type: float
    description: Remaining volume in mL for the first 8-hour period
  - name: catch_up_rate
    type: float
    description: Infusion rate in mL/hour for the remaining time in the first 8-hour period
  - name: next_16h_rate
    type: float
    description: Infusion rate in mL/hour for the next 16-hour period
---

# Parkland Formula for Burns

## Description
The Parkland Formula is the most widely used formula for calculating fluid resuscitation requirements in burn patients. It estimates the volume of crystalloid fluid (typically lactated Ringer's solution) needed in the first 24 hours after a burn injury.

## Clinical Use Case
Used for initial fluid resuscitation planning in patients with major burns (typically ≥20% TBSA in adults or ≥10% TBSA in children/elderly). This calculator determines the total fluid volume, divides it between the first 8 hours and the next 16 hours, and adjusts for the time elapsed since injury to calculate catch-up infusion rates.

## Calculation Steps
1. **Total 24-hour fluid volume** = 4 × weight(kg) × %TBSA (mL)
2. **First 8-hour volume** = Total volume ÷ 2 (given from time of injury to hour 8)
3. **Next 16-hour volume** = Total volume ÷ 2 (given from hour 8 to hour 24)
4. **Fluid already due** = (First 8-hour volume ÷ 8) × hours_since_injury (if ≤ 8 hours)
5. **Remaining first 8-hour volume** = First 8-hour volume − Fluid already due
6. **Catch-up rate** = Remaining first 8-hour volume ÷ (8 − hours_since_injury) mL/hour
7. **Next 16-hour rate** = Next 16-hour volume ÷ 16 mL/hour

## Interpretation
- The Parkland Formula provides a starting point for fluid resuscitation; actual rates must be titrated to maintain urine output of 0.5–1.0 mL/kg/hour in adults.
- The formula uses only crystalloid (lactated Ringer's) for the first 24 hours.
- After 24 hours, colloid may be introduced and maintenance fluids added.
- Patients with inhalation injury may require more fluid than calculated.
- This formula applies to partial-thickness and full-thickness burns only; first-degree burns are excluded from TBSA calculation.

## How to Run
bash
python "Parkland Formula for Burns/scripts/main.py" --patient_id <PATIENT_ID> --tbsa <TBSA_PERCENT> --hours_since_injury <HOURS>


Example:
bash
python "Parkland Formula for Burns/scripts/main.py" --patient_id P000112_f16afe9d --tbsa 36 --hours_since_injury 2


## References
- Baxter CR. Fluid volume and electrolyte changes of the early postburn period. Clin Plast Surg. 1974;1(4):693-703.
- American Burn Association. Burn Center Referral Criteria.