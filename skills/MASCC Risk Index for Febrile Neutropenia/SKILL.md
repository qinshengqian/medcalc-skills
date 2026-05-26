---
name: MASCC Risk Index for Febrile Neutropenia
description: Identifies patients at low risk for poor outcome with febrile neutropenia. A score of ≥21 indicates low risk; <21 indicates high risk for serious complications.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: mascc_score
    type: integer
    description: Total MASCC Risk Index score (0-26)
  - name: risk_category
    type: string
    description: "Low risk" (≥21) or "High risk" (<21) for serious complications
---

# MASCC Risk Index for Febrile Neutropenia

## Description
The MASCC (Multinational Association for Supportive Care in Cancer) Risk Index is a validated clinical scoring system used to stratify patients with febrile neutropenia into low-risk and high-risk categories for serious complications (e.g., death, ICU admission, hypotension). It helps guide decisions about outpatient vs. inpatient management.

## Clinical Use Case
Use in neutropenic patients (ANC <1500 cells/µL) with fever (≥38°C or 100.4°F). Do NOT use in patients with acute leukemia undergoing induction chemotherapy or allogeneic hematopoietic stem cell transplant conditioning, per IDSA guidelines.

## Calculation Steps
The MASCC Risk Index assigns points as follows:

| Factor | Criteria | Points |
|--------|----------|--------|
| Burden of illness | None or mild symptoms | +5 |
| | Moderate symptoms | +3 |
| | Severe symptoms | 0 |
| Hypotension | sBP ≥90 mmHg (No hypotension) | +5 |
| | sBP <90 mmHg (Hypotension) | 0 |
| Active COPD | No | +4 |
| | Yes | 0 |
| Type of cancer | Solid tumor | +4 |
| | Hematologic, no prior fungal infection | +4 |
| | Hematologic, prior fungal infection | 0 |
| Dehydration requiring IV fluids | No | +3 |
| | Yes | 0 |
| Status at onset of fever | Outpatient | +3 |
| | Inpatient | 0 |
| Age | <60 years | +2 |
| | ≥60 years | 0 |

**Maximum score: 26 points**

## Interpretation
- **Score ≥21**: Low risk for serious complications. Consider oral and/or outpatient empiric antibiotic therapy after discussion with oncology.
- **Score <21**: High risk for serious complications. Requires admission for IV antibiotics.

**Important caveat**: Even with a low-risk MASCC score, patients with anticipated prolonged neutropenia (>7 days), profound neutropenia (ANC <100 cells/µL), and/or significant co-morbid conditions may still warrant inpatient management. Clinical judgment should override the score in these cases.

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>


Example:
bash
python scripts/main.py --patient_id P000651_6e0df70a


## References
1. Klastersky J, et al. The Multinational Association for Supportive Care in Cancer (MASCC) risk index: a multinational scoring system for identifying low-risk febrile neutropenic cancer patients. J Clin Oncol. 2000;18(16):3038-3051.
2. Freifeld AG, et al. Clinical Practice Guideline for the Use of Antimicrobial Agents in Neutropenic Patients with Cancer: 2010 Update by the Infectious Diseases Society of America. Clin Infect Dis. 2011;52(4):e56-e93.
3. MDCalc MASCC Risk Index: https://www.mdcalc.com/calc/3913/mascc-risk-index-febrile-neutropenia