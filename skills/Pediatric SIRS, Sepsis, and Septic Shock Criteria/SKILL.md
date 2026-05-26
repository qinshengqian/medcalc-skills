---
name: Pediatric SIRS, Sepsis, and Septic Shock Criteria
description: Classifies pediatric patients (including neonates) into SIRS, Sepsis, Severe Sepsis, or Septic Shock based on the 2005 International Pediatric Sepsis Consensus Conference criteria (Goldstein et al.).
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: sirs_present
    type: boolean
    description: Whether the patient meets SIRS criteria (≥2 of 4 criteria, one must be temperature or WBC)
  - name: sirs_criteria_met
    type: string
    description: List of which SIRS criteria are met (temperature, heart_rate, respiratory_rate, leukocyte_bands)
  - name: sepsis_present
    type: boolean
    description: Whether the patient meets sepsis criteria (SIRS + suspected/proven infection)
  - name: severe_sepsis
    type: boolean
    description: Whether the patient meets severe sepsis criteria (sepsis + organ dysfunction)
  - name: septic_shock
    type: boolean
    description: Whether the patient meets septic shock criteria (sepsis + cardiovascular dysfunction)
---

# Pediatric SIRS, Sepsis, and Septic Shock Criteria

## Description
This calculator systematically classifies pediatric patients (including neonates) into SIRS, Sepsis, Severe Sepsis, or Septic Shock based on the 2005 International Pediatric Sepsis Consensus Conference criteria published by Goldstein et al. in Pediatric Critical Care Medicine.

## Clinical Use Case
- Used to risk-stratify pediatric patients with suspected infection
- Guides escalation of care, empiric antibiotic initiation, and level of monitoring
- Particularly important in neonates with maternal risk factors for early-onset sepsis
- Helps distinguish between systemic inflammatory response, sepsis, and septic shock

## Calculation Steps

### Step 1: SIRS Criteria Assessment
Requires ≥2 of 4 criteria, at least one must be temperature or leukocyte abnormality:

1. **Temperature**: Core temperature >38.5°C or <36°C (age-adjusted thresholds)
2. **Heart Rate**: Tachycardia or bradycardia (age-adjusted thresholds)
   - Neonates 0-7 days: tachycardia >180 bpm, bradycardia <100 bpm
   - Neonates 7-30 days: tachycardia >180 bpm, bradycardia <100 bpm
   - Infants 1-12 months: tachycardia >180 bpm, bradycardia <90 bpm
   - Children 1-2 years: tachycardia >160 bpm
   - Children 2-5 years: tachycardia >140 bpm
   - Children 5-12 years: tachycardia >130 bpm
   - Children 12-18 years: tachycardia >110 bpm
3. **Respiratory Rate**: Tachypnea (age-adjusted thresholds)
   - Neonates 0-7 days: >60 breaths/min
   - Neonates 7-30 days: >60 breaths/min
   - Infants 1-12 months: >50 breaths/min
   - Children 1-2 years: >40 breaths/min
   - Children 2-5 years: >35 breaths/min
   - Children 5-12 years: >30 breaths/min
   - Children 12-18 years: >20 breaths/min
4. **Leukocyte Count**: WBC abnormal for age OR >10% immature (band) forms

### Step 2: Sepsis
SIRS + suspected or proven infection (based on clinical assessment, maternal risk factors, culture data)

### Step 3: Severe Sepsis
Sepsis + one of the following:
- Cardiovascular organ dysfunction (hypotension despite fluids, need for vasopressors, cap refill >5 sec, mottling, lactate >4 mmol/L)
- ARDS
- ≥2 other organ dysfunctions (respiratory, hematologic, neurological, renal, hepatic)

### Step 4: Septic Shock
Sepsis + cardiovascular organ dysfunction

## Interpretation
- **SIRS only**: Systemic inflammation present; monitor for progression; consider infection workup
- **Sepsis**: Infection likely; initiate empiric antibiotics and close monitoring
- **Severe Sepsis**: Organ dysfunction present; aggressive resuscitation, ICU-level care, broad-spectrum antibiotics
- **Septic Shock**: Life-threatening; immediate hemodynamic support, vasopressors if needed, ICU care

## References
- Goldstein B, Giroir B, Randolph A. International pediatric sepsis consensus conference: definitions for sepsis and organ dysfunction in pediatrics. Pediatr Crit Care Med. 2005;6(1):2-8.
- Surviving Sepsis Campaign: International Guidelines for Management of Septic Shock and Sepsis-Associated Organ Dysfunction in Children (2020)

## How to Run
bash
python "Pediatric SIRS, Sepsis, and Septic Shock Criteria/scripts/main.py" --patient_id <PATIENT_ID>
