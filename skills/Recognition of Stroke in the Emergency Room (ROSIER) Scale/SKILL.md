---
name: Recognition of Stroke in the Emergency Room (ROSIER) Scale
description: A clinical assessment tool to help differentiate acute stroke from stroke mimics in the emergency department
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: rosier_score
    type: integer
    description: The total ROSIER score ranging from -3 to +6
  - name: interpretation
    type: string
    description: Clinical interpretation of the score (likely stroke vs likely mimic)
  - name: component_scores
    type: object
    description: Individual component scores for each ROSIER criterion
---

# Recognition of Stroke in the Emergency Room (ROSIER) Scale

## Description
The ROSIER scale is a validated clinical assessment tool designed to help emergency physicians differentiate acute stroke from stroke mimics (conditions that present with stroke-like symptoms but are not caused by cerebrovascular disease). It combines negative predictors (stroke mimics) and positive predictors (true stroke) into a single scoring system.

## Clinical Use Case
- Used in the Emergency Department for patients presenting with acute neurological symptoms
- Helps guide early decision-making about stroke pathway activation
- Should be used alongside glucose measurement (hypoglycemia must be excluded as a mimic)
- Does NOT replace neuroimaging for definitive diagnosis

## Calculation Steps

### Step 1: Assess Negative Predictors (Stroke Mimics)
Each negative predictor scores **-1** if present:

| Criterion | Score | Description |
|-----------|-------|-------------|
| Loss of consciousness / Syncope | -1 | Any reported or witnessed loss of consciousness |
| Seizure activity | -1 | Observed seizure or witnessed seizure at onset |
| Headache (new or worsening) | -1 | New onset or significantly worsened headache |

### Step 2: Assess Positive Predictors (Stroke Signs)
Each positive predictor scores **+1** if present:

| Criterion | Score | Description |
|-----------|-------|-------------|
| Face weakness (asymmetric) | +1 | Unilateral facial droop or asymmetry on examination |
| Arm weakness (asymmetric) | +1 | Unilateral arm weakness, drift, or pronator drift |
| Leg weakness (asymmetric) | +1 | Unilateral leg weakness or drift on examination |
| Speech disturbance | +1 | Aphasia, dysarthria, or other speech impairment |
| Visual field defect | +1 | Hemianopia, quadrantanopia, or other field cut |
| Brainstem or cerebellar signs | +1 | Ataxia, nystagmus, diplopia, dysphagia, or other posterior circulation signs |

### Step 3: Calculate Total Score
**ROSIER Score = Sum of all positive and negative predictor scores**

Range: -3 to +6

### Step 4: Exclude Hypoglycemia
Blood glucose must be checked. Hypoglycemia (glucose < 60 mg/dL or < 3.3 mmol/L) can mimic stroke and must be corrected before applying the scale.

## Interpretation

| Score | Interpretation |
|-------|---------------|
| **≥ 1** | Likely acute stroke – activate stroke pathway, urgent neuroimaging recommended |
| **≤ 0** | Likely stroke mimic – but stroke cannot be excluded; neuroimaging still recommended |

**Important Notes:**
- A score ≤ 0 does NOT exclude stroke; it simply suggests a mimic is more likely
- All patients with acute neurological deficits should still receive neuroimaging
- The scale is most useful when applied early in the clinical assessment
- Glucose must always be checked before applying the score

## References
- Nor AM, Davis J, Sen B, et al. The Recognition of Stroke in the Emergency Room (ROSIER) scale: development and validation of a stroke recognition instrument. Lancet Neurol. 2005;4(11):727-734.
- MDCalc: ROSIER Scale for Stroke Recognition

## How to Run
bash
python "Recognition of Stroke in the Emergency Room (ROSIER) Scale/scripts/main.py" --patient_id <PATIENT_ID>
