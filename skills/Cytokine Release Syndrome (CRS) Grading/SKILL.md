---
name: Cytokine Release Syndrome (CRS) Grading
description: ASTCT consensus grading for CRS and ICANS severity based on temperature, hypotension, hypoxia, and neurotoxicity
inputs:
  - name: patient_id
    type: string
    description: Patient identifier used to retrieve clinical data from EHR
  - name: temperature
    type: float
    description: Override current temperature in °C (e.g., 38.9)
  - name: hypotension_fluid_bolus
    type: boolean
    description: Override - hypotension requiring IV fluid bolus (CRS Grade 2)
  - name: hypotension_vasopressor
    type: boolean
    description: Override - hypotension requiring vasopressor(s) (CRS Grade 3)
  - name: hypotension_multi_vasopressor
    type: boolean
    description: Override - hypotension requiring multiple vasopressors >24h (CRS Grade 4)
  - name: hypoxia_low_flow
    type: boolean
    description: Override - hypoxia requiring low-flow O2 ≤6L/min (CRS Grade 2)
  - name: hypoxia_high_flow
    type: boolean
    description: Override - hypoxia requiring high-flow O2/facemask (CRS Grade 3)
  - name: hypoxia_positive_pressure
    type: boolean
    description: Override - hypoxia requiring positive pressure ventilation (CRS Grade 4)
  - name: neuro_symptoms
    type: string
    description: Override - description of neurologic symptoms for ICANS grading
outputs:
  - name: crs_grade
    type: integer
    description: CRS grade (0-4) based on ASTCT consensus criteria
  - name: icans_grade
    type: integer
    description: ICANS grade (0-4) based on ASTCT consensus criteria
  - name: fever_grade
    type: string
    description: Fever category contributing to CRS grade
  - name: hypotension_grade
    type: string
    description: Hypotension category contributing to CRS grade
  - name: hypoxia_grade
    type: string
    description: Hypoxia category contributing to CRS grade
  - name: organ_toxicity_notes
    type: string
    description: Additional organ toxicities noted (graded separately per CTCAE)
---

# Cytokine Release Syndrome (CRS) Grading

## Description
This calculator grades the severity of Cytokine Release Syndrome (CRS) using the American Society for Transplantation and Cellular Therapy (ASTCT) consensus grading system. CRS is a systemic inflammatory response commonly seen after CAR T-cell therapy and other immune effector cell therapies.

## Clinical Use Case
Used to assess the severity of CRS in patients who have received CAR T-cell therapy, bispecific antibodies, or other immune effector cell therapies. Proper grading guides treatment decisions including tocilizumab administration and corticosteroid use.

## Calculation Steps
The ASTCT CRS grading system assigns grade based on the most severe criterion across three domains:

### Grade 1
- Fever (temperature ≥38.0°C)
- No hypotension
- No hypoxia

### Grade 2
- Hypotension responds to IV fluids or low-dose vasopressor
- Hypoxia requiring low-flow nasal cannula (≤6L/min) or blow-by
- Fever present

### Grade 3
- Hypotension requiring high-dose or multiple vasopressors
- Hypoxia requiring high-flow nasal cannula, facemask, non-rebreather, or Venturi mask (FiO2 ≥40%)
- Fever present

### Grade 4
- Hypotension requiring multiple vasopressors AND vasopressors required for >24h
- Hypoxia requiring positive pressure ventilation (CPAP, BiPAP, intubation/mechanical ventilation)
- Life-threatening organ toxicity

### Key Rules
1. **Fever is required** for any CRS grade (temperature ≥38.0°C per ASTCT)
2. The overall CRS grade equals the **highest grade** across the three domains (fever, hypotension, hypoxia)
3. Organ toxicities (hepatic, renal, cardiac, etc.) are graded separately per CTCAE but do not upgrade the ASTCT CRS grade
4. If no fever is documented, CRS cannot be formally graded (consider alternative diagnoses)

## Interpretation
- **Grade 1**: Supportive care; monitor closely
- **Grade 2**: Consider tocilizumab; supportive care including IV fluids and supplemental O2 as needed
- **Grade 3**: Tocilizumab ± corticosteroids; may require ICU-level care
- **Grade 4**: Tocilizumab + corticosteroids; ICU care with vasopressor and ventilatory support

## References
- Lee DW, et al. ASTCT Consensus Grading for Cytokine Release Syndrome and Neurologic Toxicity associated with Immune Effector Cells. Biol Blood Marrow Transplant. 2019;25(4):625-638.
- Neelapu SS, et al. Chimeric antigen receptor T-cell therapy — assessment and management of toxicities. Nat Rev Clin Oncol. 2018;15(1):47-62.

## ICANS Grading (Immune Effector Cell-Associated Neurotoxicity Syndrome)

The ASTCT also provides consensus grading for ICANS, which is assessed separately from CRS:

### ICANS Grade 1
- Minor symptoms: attention deficit, mild dysgraphia, mild confusion, word-finding difficulty

### ICANS Grade 2
- Moderate symptoms: decreased level of consciousness (awakening to voice), disorientation, visible dysgraphia, expressive aphasia, lethargy

### ICANS Grade 3
- Severe symptoms: decreased level of consciousness (awakening to stimulus), seizures, focal motor findings, inability to protect airway

### ICANS Grade 4
- Life-threatening: coma, status epilepticus, loss of airway protection

## How to Run

### Basic (EHR data only)
bash
python "Cytokine Release Syndrome (CRS) Grading/scripts/main.py" --patient_id <PATIENT_ID>


### With clinical overrides (for real-time post-infusion assessment)
bash
python "Cytokine Release Syndrome (CRS) Grading/scripts/main.py" --patient_id <PATIENT_ID> --temperature 38.9 --hypotension_fluid_bolus --neuro_symptoms "word-finding difficulty and mild confusion"


### Available override flags
- `--temperature FLOAT` - Current temperature in °C
- `--hypotension_fluid_bolus` - Hypotension responding to IV fluids (CRS Grade 2)
- `--hypotension_vasopressor` - Hypotension requiring vasopressor(s) (CRS Grade 3)
- `--hypotension_multi_vasopressor` - Multiple vasopressors >24h (CRS Grade 4)
- `--hypoxia_low_flow` - Low-flow O2 ≤6L/min (CRS Grade 2)
- `--hypoxia_high_flow` - High-flow O2/facemask (CRS Grade 3)
- `--hypoxia_positive_pressure` - Positive pressure ventilation (CRS Grade 4)
- `--neuro_symptoms TEXT` - Description of neurologic symptoms for ICANS grading
