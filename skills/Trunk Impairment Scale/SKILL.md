---
name: Trunk Impairment Scale
description: Quantifies motor impairment of the trunk in sitting position, assessing static sitting balance, dynamic sitting balance, and trunk coordination. Originally developed for stroke, also validated in Parkinson's disease.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: static_sitting_balance
    type: integer
    description: Static sitting balance subscale score (0-7)
  - name: dynamic_sitting_balance
    type: integer
    description: Dynamic sitting balance subscale score (0-10)
  - name: trunk_coordination
    type: integer
    description: Trunk coordination subscale score (0-6)
  - name: total_tis_score
    type: integer
    description: Total Trunk Impairment Scale score (0-23)
---

# Trunk Impairment Scale

## Description
The Trunk Impairment Scale (TIS) is a clinical assessment tool that quantifies motor impairment of the trunk in the sitting position. It evaluates three domains: static sitting balance, dynamic sitting balance, and trunk coordination. The scale was originally developed by Verheyden et al. (2004) for stroke patients and has been validated for use in Parkinson's disease.

## Clinical Use Case
The TIS is used when a patient with Parkinson's disease (or stroke) demonstrates postural instability and the clinician needs to systematically assess trunk control. It is particularly relevant for patients at Modified Hoehn and Yahr Stage 3 or higher, where postural instability becomes clinically evident. The TIS helps quantify the severity of trunk impairment, identify specific deficits (static vs. dynamic vs. coordination), guide rehabilitation planning, and track progress over time.

## Calculation Steps

### Administration Protocol
- Starting position: Patient sits on the edge of a bed/table without back or arm support, thighs fully on surface, knees at 90°, feet hip-width apart flat on the floor, arms resting on legs, head and trunk in midline.
- Each item can be performed 3 times; the highest score is recorded.
- If the patient scores 0 on Item 1 (cannot maintain static sitting for 10 seconds), the total score is 0.

### Subscale 1: Static Sitting Balance (max 7 points)
- Item 1: Patient maintains starting position without support for 10 seconds (No=0, Yes=2)
- Item 2: Patient maintains sitting while examiner moves trunk to neutral (scored 0-3)
- Item 3: Patient maintains sitting after small perturbation (scored 0-2)

### Subscale 2: Dynamic Sitting Balance (max 10 points)
- 10 items assessing lateral flexion, rotation, and reaching movements from sitting
- Each item scored 0-1 or 0-2 based on quality and range of movement

### Subscale 3: Coordination (max 6 points)
- 4 items assessing timed or quality-based trunk rotation movements
- Each item scored 0-2 based on speed, fluidity, and accuracy

### Scoring from Clinical Documentation
When item-level data is not available in structured form, the TIS is estimated from documented clinical findings:
- **Static Sitting Balance**: If "maintains unsupported sitting for at least 10 seconds" is documented → 2 points (minimum qualifying score). Additional items scored based on documented observations of perturbation response.
- **Dynamic Sitting Balance**: Estimated from qualitative descriptors: "moderately reduced" ≈ 6/10, "mildly reduced" ≈ 8/10, "severely reduced" ≈ 3/10.
- **Trunk Coordination**: Estimated from qualitative descriptors: "mildly to moderately impaired" ≈ 4/6, "mildly impaired" ≈ 5/6, "moderately impaired" ≈ 3/6, "severely impaired" ≈ 1/6.

### Total Score
Total TIS = Static Sitting Balance + Dynamic Sitting Balance + Trunk Coordination (range 0-23)

## Interpretation
- **0**: Complete trunk impairment / unable to maintain static sitting
- **1-7**: Severe trunk impairment
- **8-15**: Moderate trunk impairment
- **16-20**: Mild trunk impairment
- **21-23**: Minimal/no trunk impairment

Higher scores indicate better trunk control. Patients with moderate trunk impairment (8-15) have increased fall risk and typically benefit from targeted trunk rehabilitation exercises.

## References
- Verheyden G, Nieuwboer A, Mertin J, et al. The Trunk Impairment Scale: a new tool to measure motor impairment of the trunk after stroke. Clin Rehabil. 2004;18(4):397-406.
- Verheyden G, Nieuwboer A, Feys H, et al. Validity of the trunk impairment scale as a measure of trunk performance in people with Parkinson's disease. Phys Ther. 2012;92(3):440-450.
- MDcalc: https://www.mdcalc.com/calc/3979/trunk-impairment-scale

## How to Run
bash
python "Trunk Impairment Scale/scripts/main.py" --patient_id <PATIENT_ID>
