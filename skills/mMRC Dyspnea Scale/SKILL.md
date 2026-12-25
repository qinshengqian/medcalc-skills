---
name: mMRC (Modified Medical Research Council) Dyspnea Scale
description: Grades the severity of breathlessness during daily activities based on patient-reported symptoms
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier
outputs:
  - name: mMRC_score
    type: integer
    description: mMRC dyspnea grade (0-4)
  - name: mMRC_description
    type: string
    description: Description corresponding to the mMRC grade
---

# mMRC (Modified Medical Research Council) Dyspnea Scale

## Description
The mMRC Dyspnea Scale is a simple 5-point (0-4) scale that grades the effect of breathlessness on daily activities. It is widely used in COPD assessment and is one of the components of the GOLD ABCD assessment tool for COPD management.

## Clinical Use Case
Used to assess baseline functional limitation due to dyspnea in patients with COPD or other chronic respiratory diseases. Helps guide treatment decisions, prognosis, and need for pulmonary rehabilitation.

## Scale Definition
| Grade | Description |
|-------|-------------|
| 0     | I only get breathless with strenuous exercise |
| 1     | I get short of breath when hurrying on level ground or walking up a slight hill |
| 2     | I walk slower than people of the same age on level ground because of breathlessness, or I have to stop for breath when walking at my own pace on level ground |
| 3     | I stop for breath after walking about 100 yards (or after a few minutes) on level ground |
| 4     | I am too breathless to leave the house or I am breathless when dressing/undressing |

## Calculation Steps
1. Query the patient's admission records for descriptions of baseline dyspnea and functional status.
2. Analyze clinical notes for keywords related to exertional limitation:
   - Grade 0: No breathlessness except with strenuous exercise
   - Grade 1: Breathlessness with hurrying or walking up inclines
   - Grade 2: Slower walking pace than peers due to breathlessness, or stopping for breath when walking at own pace on level ground
   - Grade 3: Stopping for breath after ~100 yards or a few minutes on level ground
   - Grade 4: Breathless at rest, unable to leave house, or breathless with dressing/undressing
3. Consider supporting clinical data: FEV1 severity, home oxygen use, chronic CO2 retention, and other indicators of disease severity.
4. Assign the highest grade that applies based on the patient's baseline (not exacerbation) functional status.

## Interpretation
- mMRC 0-1: Less symptomatic (GOLD Group A or B consideration)
- mMRC ≥2: More symptomatic (GOLD Group B or D consideration)
- mMRC ≥2 is often used as a threshold for considering pulmonary rehabilitation referral

## References
1. Fletcher CM, et al. Br Med J. 1959;1(5120):257-66.
2. GOLD 2023 Report: Global Strategy for Prevention, Diagnosis and Management of COPD.

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>
