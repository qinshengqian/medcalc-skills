---
name: Spetzler-Martin Score
description: Grades arteriovenous malformation (AVM) surgical risk based on nidus size, eloquence of adjacent brain, and venous drainage pattern.
inputs:
  - name: nidus_size_cm
    type: float
    description: Maximum diameter of the AVM nidus in centimeters
  - name: eloquent_location
    type: boolean
    description: Whether the AVM is in eloquent brain area (sensorimotor, language, visual, thalamus, hypothalamus, internal capsule, brainstem, cerebellar peduncles)
  - name: deep_venous_drainage
    type: boolean
    description: Whether the AVM has deep venous drainage (internal cerebral veins, basal veins, precentral cerebellar vein)
outputs:
  - name: spetzler_martin_score
    type: integer
    description: Total Spetzler-Martin score (1-5)
  - name: grade
    type: string
    description: Spetzler-Martin grade classification
---

# Spetzler-Martin Score

## Description
The Spetzler-Martin grading system classifies arteriovenous malformations (AVMs) based on three key anatomical features to estimate surgical risk and guide treatment decisions. It is the most widely used AVM classification system.

## Clinical Use Case
Used when a cerebral AVM is identified on imaging to:
- Estimate surgical resection risk
- Guide treatment planning (microsurgery vs. radiosurgery vs. embolization vs. conservative management)
- Communic prognosis to patients and families

## Calculation Steps

### Step 1: Assign Nidus Size Points
- Small (<3 cm): 1 point
- Medium (3-6 cm): 2 points
- Large (>6 cm): 3 points

### Step 2: Assign Eloquence Points
- Non-eloquent location: 0 points
- Eloquent location: 1 point

Eloquent areas include: sensorimotor cortex, language areas (Broca's, Wernicke's), visual cortex, thalamus, hypothalamus, internal capsule, brainstem, cerebellar peduncles, deep cerebellar nuclei.

### Step 3: Assign Venous Drainage Points
- Superficial drainage only: 0 points
- Deep venous drainage (any): 1 point

Deep drainage involves internal cerebral veins, basal veins of Rosenthal, precentral cerebellar vein, or other deep venous pathways.

### Step 4: Sum Points
Total Score = Nidus Size Points + Eloquence Points + Venous Drainage Points

## Interpretation

| Grade (Score) | Surgical Risk Description |
|---------------|--------------------------|
| Grade I (1)   | Low risk, excellent surgical candidate |
| Grade II (2)  | Low-moderate risk, good surgical candidate |
| Grade III (3) | Moderate risk, surgery vs. multimodal treatment |
| Grade IV (4)  | High risk, multimodal treatment recommended |
| Grade V (5)   | Very high risk, surgery generally not recommended |
| Grade VI (6+) | Inoperable by definition (supplemental Spetzler) |

## References
- Spetzler RF, Martin NA. A proposed grading system for arteriovenous malformations. J Neurosurg. 1986;65(4):476-483.
- Spetzler RF, Ponce FA. A 3-tier classification of cerebral AVMs. J Neurosurg. 2011;114(3):842-849.

## How to Run

python Spetzler-Martin Score/scripts/main.py --patient_id <PATIENT_ID>
