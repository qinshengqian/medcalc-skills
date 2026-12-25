---
name: Immune Effector Cell-Associated Neurotoxicity Syndrome (ICANS) Consensus Grading for Adults
description: Grades ICANS neurotoxicity severity (Grade 0-4) in adult patients receiving immune effector cell therapy (e.g., CAR T-cells), based on ICE score, level of consciousness, seizure activity, motor findings, and elevated ICP/cerebral edema.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR system
outputs:
  - name: ice_score
    type: integer
    description: Immune Effector Cell Encephalopathy score (0-10)
  - name: consciousness_level
    type: string
    description: Level of consciousness description
  - name: seizure
    type: string
    description: Whether seizure activity is present
  - name: motor_findings
    type: string
    description: Description of motor findings
  - name: elevated_icp
    type: string
    description: Whether elevated ICP or cerebral edema is present
  - name: icans_grade
    type: integer
    description: ICANS grade (0-4)
  - name: icans_severity
    type: string
    description: ICANS severity category label
---

# Immune Effector Cell-Associated Neurotoxicity Syndrome (ICANS) Consensus Grading for Adults

## Description
ICANS is a clinical and neuropsychiatric syndrome that can occur after immune effector cell (IEC) therapy such as CAR T-cell infusion. This consensus grading system provides a standardized framework for assessing and grading the severity of neurotoxicity based on objective clinical parameters.

## Clinical Use Case
This tool is used to:
- Establish baseline neurotoxicity grade before IEC therapy (typically Grade 0)
- Serially monitor and grade ICANS after IEC infusion
- Guide management decisions including monitoring frequency, pharmacologic intervention (e.g., tocilizumab, corticosteroids), and ICU-level care

## Calculation Steps

### Step 1: Calculate ICE Score (0-10 points)
Assess the following components:
- **Orientation** (4 points): Correctly states year (1), month (1), city/hospital name (1), and own name (1)
- **Naming** (1 point): Able to name 3 objects shown (e.g., "clock, button, spoon")
- **Command following** (1 point): Able to follow simple commands (e.g., "show me 2 fingers" or "close your eyes and stick out your tongue")
- **Writing** (1 point): Able to write a standard legible sentence
- **Attention** (1 point): Able to count backwards from 100 by 10
- **Motor function** (2 points): No motor impairment (2), mild impairment (1), severe impairment (0)

### Step 2: Assess Level of Consciousness
- Fully awake
- Lethargic (easily aroused)
- Obtunded (difficult to arouse)
- Comatose (unresponsive)

### Step 3: Assess for Seizure Activity
- None
- Any clinical seizure (focal or generalized)
- Life-threatening prolonged seizure (>5 minutes)

### Step 4: Assess Motor Findings
- None
- Focal motor findings
- Severe motor findings (e.g., severe paresis, paraplegia)

### Step 5: Assess for Elevated ICP/Cerebral Edema
- None
- Elevated ICP or cerebral edema on imaging/clinical assessment

### Step 6: Determine ICANS Grade

| Parameter | Grade 0 | Grade 1 | Grade 2 | Grade 3 | Grade 4 |
|-----------|---------|---------|---------|---------|---------|
| ICE Score | 10 | 7-9 | 3-6 | 0-2 | 0 |
| Consciousness | Awake | Awake | Lethargic | Obtunded | Comatose |
| Seizure | None | None | None | Any seizure | Life-threatening prolonged seizure |
| Motor | None | None | None | Focal findings | Severe findings |
| Elevated ICP | No | No | No | No | Yes |

**The overall grade is the HIGHEST grade across all categories.**

## Interpretation

- **Grade 0**: No neurotoxicity. Baseline/normal function.
- **Grade 1**: Mild neurotoxicity. Continue monitoring. May not require specific intervention.
- **Grade 2**: Moderate neurotoxicity. Consider supportive care and closer monitoring. Corticosteroids may be considered.
- **Grade 3**: Severe neurotoxicity. Requires aggressive management with corticosteroids. ICU-level care often indicated. Hold IEC therapy.
- **Grade 4**: Life-threatening neurotoxicity. Requires emergent intervention, ICU care, high-dose corticosteroids, and neurology consultation.

## References
- Lee DW, et al. ASTCT Consensus Grading for Cytokine Release Syndrome and Neurologic Toxicity Associated with Immune Effector Cells. Biol Blood Marrow Transplant. 2019;25(4):625-638.
- Neelapu SS, et al. Chimeric antigen receptor T-cell therapy — assessment and management of toxicities. Nat Rev Clin Oncol. 2018;15(1):47-62.

## How to Run
bash
python "Immune Effector Cell-Associated Neurotoxicity Syndrome (ICANS) Consensus Grading for Adults/scripts/main.py" --patient_id <PATIENT_ID>
