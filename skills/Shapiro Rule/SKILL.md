---
name: Shapiro Rule
description: Determines if an ED patient qualifies for a blood culture based on major and minor clinical criteria
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: shapiro_score
    type: integer
    description: Total Shapiro Rule score
  - name: major_criteria
    type: integer
    description: Number of major criteria met (temperature >=39.4°C, suspected endocarditis)
  - name: minor_criteria
    type: integer
    description: Number of minor criteria met (vascular catheter, chills, vomiting, hypotension, WBC>18k, bands>5%, platelets<150k, creatinine>2.0, age>65)
  - name: culture_indicated
    type: boolean
    description: Whether blood culture is indicated (>=1 major criterion or >=2 minor criteria)
---

# Shapiro Rule

## Description
The Shapiro Rule is a clinical prediction rule developed to identify emergency department patients at risk for bacteremia who should have blood cultures obtained. It uses a combination of major and minor criteria to determine whether blood cultures are indicated.

## Clinical Use Case
Used in the emergency department when evaluating a patient with suspected infection to determine whether blood cultures should be drawn prior to antibiotic administration. This is particularly relevant for patients with sepsis, fever of unknown origin, or other signs of systemic infection.

## Calculation Steps

### Major Criteria
1. **Temperature ≥ 39.4°C (103.0°F)** — 3 points
2. **Suspected endocarditis** — 3 points

### Minor Criteria
3. **Indwelling vascular catheter** — 2 points
4. **Age > 65 years** — 1 point
5. **Temperature 38.3–39.3°C** — 1 point (only if not already scored as major)
6. **Chills** — 1 point
7. **Vomiting** — 1 point
8. **Hypotension (SBP < 90 mmHg)** — 1 point
9. **WBC > 18,000 cells/mm³** — 1 point
10. **Bands > 5%** — 1 point
11. **Platelets < 150,000 cells/mm³** — 1 point
12. **Creatinine > 2.0 mg/dL** — 1 point

### Decision Rule
- **Blood culture is indicated** if ≥1 major criterion OR ≥2 minor criteria are met
- **Blood culture is NOT indicated** if 0 major criteria AND <2 minor criteria

## Interpretation
- **Culture Indicated**: Draw blood cultures BEFORE administering antibiotics. This patient is at sufficient risk for bacteremia to warrant microbiological evaluation.
- **Culture Not Indicated**: The risk of bacteremia is low enough that blood cultures may not be necessary, though clinical judgment should always prevail.

## Data Sources (EHR)
- **patient_information**: Birth date (for age calculation)
- **vital_signs**: Temperature, systolic blood pressure
- **laboratory_result**: WBC, bands %, platelet count, creatinine
- **diagnostic_record**: Check for endocarditis diagnosis
- **Clinical documentation**: Chills, vomiting, indwelling vascular catheter status

## References
- Shapiro NI, Wolfe RE, Wright SB, Moore R, Bates DW. Who needs a blood culture? A prospectively derived and validated prediction rule. J Emerg Med. 2008;34(3):255-264.
- MDCalc: Shapiro Rule. https://www.mdcalc.com/calc/10513/shapiro-rule

## How to Run
bash
python "Shapiro Rule/scripts/main.py" --patient_id <PATIENT_ID>
