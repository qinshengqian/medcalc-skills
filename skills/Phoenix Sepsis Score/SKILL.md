---
name: Phoenix Sepsis Score
description: Evaluates for sepsis and septic shock in children by quantifying organ dysfunction across respiratory, cardiovascular, coagulation, and neurological domains.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to query the EHR database for clinical data.
outputs:
  - name: respiratory_score
    type: integer
    description: Respiratory domain score (0-3 points) based on PaO2/SpO2 and respiratory support level.
  - name: cardiovascular_score
    type: integer
    description: Cardiovascular domain score (0-6 points) based on vasoactive medications, lactate, and MAP.
  - name: coagulation_score
    type: integer
    description: Coagulation domain score (0-2 points) based on platelets, INR, D-dimer, and fibrinogen.
  - name: neurological_score
    type: integer
    description: Neurological domain score (0-2 points) based on GCS and pupillary response.
  - name: total_phoenix_score
    type: integer
    description: Total Phoenix Sepsis Score (sum of all domain scores, range 0-13).
  - name: sepsis_criteria_met
    type: boolean
    description: Whether the patient meets Phoenix sepsis criteria (total score ≥2 with suspected infection).
  - name: septic_shock_criteria_met
    type: boolean
    description: Whether the patient meets Phoenix septic shock criteria (total score ≥2 AND cardiovascular score ≥1).
---

# Phoenix Sepsis Score

## Description
The Phoenix Sepsis Score is a validated tool developed by the SCCM Pediatric Sepsis Definition Task Force (2024) to identify and quantify organ dysfunction in children with suspected or confirmed infection. It replaces the previous SIRS-based pediatric sepsis definition with an organ dysfunction-based approach.

## Clinical Use Case
Use in pediatric patients (including term neonates) with suspected sepsis to:
- Determine if sepsis criteria are met (score ≥2)
- Identify septic shock (score ≥2 with ≥1 cardiovascular point)
- Quantify illness severity to guide level of care and monitoring
- Risk-stratify for mortality and resource needs

**Important Limitations:**
- Age is NOT adjusted for prematurity
- Should NOT be used in patients ≥18 years of age
- Should NOT be used in preterm infants (<37 weeks gestation at birth)
- Should NOT be used during birth hospitalizations

## Calculation Steps

### Respiratory Domain (max 3 points)
Based on the worst value of PaO2 or SpO2 AND respiratory support level:
- **SpO2-based scoring (with FiO2 ≥50%):**
  - SpO2 ≥92%: 0 points
  - SpO2 85-91.9%: 1 point
  - SpO2 <85%: 2 points
- **PaO2-based scoring:**
  - PaO2 ≥50 mmHg: 0 points
  - PaO2 40-49.9 mmHg: 1 point
  - PaO2 <40 mmHg: 2 points
- **Respiratory support add-on:**
  - None: 0 points
  - Any, excluding IMV: +1 point
  - IMV: +3 points (replaces above)

### Cardiovascular Domain (max 6 points)
1. **Vasoactive medications** (includes any dose of epinephrine, norepinephrine, dopamine, dobutamine, milrinone, vasopressin):
   - None: 0 points
   - 1 vasoactive: +1 point
   - ≥2 vasoactives: +2 points
2. **Lactate** (arterial or venous):
   - <5 mmol/L: 0 points
   - 5-10.9 mmol/L: +1 point
   - >10.9 mmol/L: +2 points
3. **MAP** (age-adjusted hypotension):
   - MAP within age-appropriate range: 0 points
   - MAP below age-adjusted threshold: +1 point

### Coagulation Domain (max 2 points)
Any of the following (max 2 points total):
- Platelets <100 x10³/μL: +1 point
- INR >1.3: +1 point
- D-dimer >2 mg/L FEU: +1 point
- Fibrinogen <100 mg/dL: +1 point

### Neurological Domain (max 2 points)
- GCS >10 with reactive pupils: 0 points
- GCS ≤10: +1 point
- Fixed pupils bilaterally: +2 points

## Interpretation
- **Score 0-1:** Does not meet Phoenix sepsis criteria; organ dysfunction insufficient for sepsis diagnosis by Phoenix standards
- **Score ≥2:** Meets criteria for sepsis (with suspected infection)
- **Score ≥2 with ≥1 cardiovascular point:** Meets criteria for septic shock
- **Score ≥6:** Very high mortality risk; requires intensive care with vasoactive support readiness

## References
1. Schlapbach LJ, Straney L, Bellomo R, et al. International Consensus Criteria for Pediatric Sepsis and Septic Shock. JAMA. 2024;331(8):665-674.
2. Sanchez-Pinto LN, Bennett TD, Cvijanovich NZ, et al. Development and Validation of the Phoenix Criteria for Pediatric Sepsis and Septic Shock. JAMA. 2024;331(8):675-686.
3. MDCalc Phoenix Sepsis Score: https://www.mdcalc.com/calc/10509/phoenix-sepsis-score

## How to Run
Execute the skill script with the patient ID:
bash
python "Phoenix Sepsis Score/scripts/main.py" --patient_id <PATIENT_ID>
