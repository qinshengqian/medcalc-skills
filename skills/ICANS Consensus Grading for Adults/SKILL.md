---
name: Immune Effector Cell-Associated Neurotoxicity Syndrome (ICANS) Consensus Grading for Adults
description: Grades the severity of neurotoxicity caused by immune effector cell therapies such as CAR T-cell treatment using the ASTCT consensus criteria.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: icans_grade
    type: integer
    description: The overall ICANS grade (0-4) based on the highest grade across all domains
  - name: ice_score_grade
    type: integer
    description: Grade contribution from ICE score domain
  - name: consciousness_grade
    type: integer
    description: Grade contribution from depressed level of consciousness domain
  - name: seizure_grade
    type: integer
    description: Grade contribution from seizure domain
  - name: motor_grade
    type: integer
    description: Grade contribution from motor findings domain
  - name: icp_grade
    type: integer
    description: Grade contribution from elevated ICP/cerebral edema domain
---

# Immune Effector Cell-Associated Neurotoxicity Syndrome (ICANS) Consensus Grading for Adults

## Description
The ICANS Consensus Grading system (Lee et al., 2019, ASTCT) provides a standardized framework for grading the severity of neurotoxicity associated with immune effector cell therapies, including CAR T-cell therapy. The overall grade is determined by the highest grade across five assessment domains.

## Clinical Use Case
This calculator is used for patients who have received immune effector cell therapies (e.g., CAR T-cells, bispecific antibodies) and are being evaluated for neurotoxicity. It helps determine the severity of ICANS to guide management decisions including level of care, corticosteroid use, antiseizure therapy, and monitoring intensity.

## Calculation Steps

The ICANS grade is determined by the **highest grade** across five domains:

### Domain 1: ICE Score (Immune Effector Cell-Associated Encephalopathy)
- Score 10 → Grade 0
- Score 7–9 → Grade 1
- Score 3–6 → Grade 2
- Score 0–2 → Grade 3
- Score 0 (patient unarousable and unable to perform ICE) → Grade 4

### Domain 2: Depressed Level of Consciousness
- Alert → Grade 0
- Awakens spontaneously → Grade 1
- Awakens to voice → Grade 2
- Awakens only to tactile stimulus → Grade 3
- Unarousable or requires vigorous/repetitive tactile stimuli (stupor/coma) → Grade 4

### Domain 3: Seizure
- No seizure → Grade 0
- Any clinical seizure (focal or generalized) that resolves rapidly, or nonconvulsive seizures on EEG that resolve with intervention → Grade 3
- Life-threatening prolonged seizure (>5 min), or repetitive clinical or electrical seizures without return to baseline → Grade 4

### Domain 4: Motor Findings
- No deep focal motor weakness → Grade 0
- Deep focal motor weakness (e.g., hemiparesis, paraparesis) → Grade 3

### Domain 5: Elevated ICP/Cerebral Edema
- No evidence of ICP/cerebral edema → Grade 0
- Focal/local edema on neuroimaging → Grade 3
- Diffuse cerebral edema on neuroimaging; decerebrate or decorticate posturing; cranial nerve VI palsy; papilledema; Cushing's triad → Grade 4

### Final ICANS Grade = max(ICE_score_grade, consciousness_grade, seizure_grade, motor_grade, ICP_grade)

## Interpretation

| ICANS Grade | Severity | Typical Management |
|-------------|----------|-------------------|
| 0 | No neurotoxicity | Routine monitoring |
| 1 | Mild | Supportive care, close monitoring |
| 2 | Moderate | Consider corticosteroids, enhanced monitoring |
| 3 | Severe | Corticosteroids, ICU-level care, antiseizure prophylaxis |
| 4 | Life-threatening | Intensive care, aggressive immunosuppression, osmotic therapy for edema |

## Important Considerations
- Non-neurological factors (e.g., sedation, infection, metabolic derangements) can confound grading; evaluate and treat alternative causes.
- ICE score should be assessed when patient is not sedated.
- Serial assessments are recommended as ICANS can progress or have delayed onset.

## References
- Lee DW, Santomasso BD, Locke FL, et al. ASTCT Consensus Grading for Cytokine Release Syndrome and Neurologic Toxicity Associated with Immune Effector Cells. Biol Blood Marrow Transplant. 2019;25(4):625-638.
- MDCalc: ICANS Consensus Grading for Adults. https://www.mdcalc.com/calc/10636

## How to Run
bash
python "ICANS Consensus Grading for Adults/scripts/main.py" --patient_id <PATIENT_ID>
