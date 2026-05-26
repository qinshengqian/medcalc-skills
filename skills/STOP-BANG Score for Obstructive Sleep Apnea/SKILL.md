---
name: STOP-BANG Score for Obstructive Sleep Apnea
description: A validated screening tool to assess the risk of obstructive sleep apnea (OSA) based on 8 clinical parameters: Snoring, Tiredness, Observed apneas, Pressure (hypertension), BMI, Age, Neck circumference, and Gender.
inputs:
  - name: snoring
    type: boolean
    description: Does the patient snore loudly (louder than talking or loud enough to be heard through closed doors)?
  - name: tired
    type: boolean
    description: Does the patient often feel tired, fatigued, or sleepy during the daytime?
  - name: observed_apnea
    type: boolean
    description: Has anyone observed the patient stop breathing or choking/gasping during sleep?
  - name: hypertension
    type: boolean
    description: Does the patient have treated or untreated hypertension?
  - name: bmi
    type: float
    description: Body Mass Index (kg/m²). Score 1 if BMI > 35.
  - name: age
    type: integer
    description: Patient age in years. Score 1 if age > 50.
  - name: neck_circumference
    type: float
    description: Neck circumference in cm. Score 1 if > 40 cm.
  - name: gender
    type: string
    description: Patient gender. Score 1 if male.
outputs:
  - name: stop_bang_score
    type: integer
    description: Total STOP-BANG score (0-8)
  - name: risk_category
    type: string
    description: Risk category - Low (0-2), Intermediate (3-4), High (5-8)
---

# STOP-BANG Score for Obstructive Sleep Apnea

## Description
The STOP-BANG questionnaire is a validated, easy-to-use screening tool designed to identify patients at risk for obstructive sleep apnea (OSA). It consists of 8 yes/no questions covering the key risk factors for OSA. The acronym STOP-BANG stands for: **S**noring, **T**ired, **O**bserved apneas, **P**ressure (hypertension), **B**MI, **A**ge, **N**eck circumference, and **G**ender.

## Clinical Use Case
Used in sleep clinics, preoperative assessment, and primary care to systematically assess the risk profile for obstructive sleep apnea. Helps determine the urgency and need for diagnostic polysomnography or home sleep testing.

## Calculation Steps
1. **S - Snoring**: Do you snore loudly? (Yes = 1, No = 0)
2. **T - Tired**: Do you often feel tired, fatigued, or sleepy during the day? (Yes = 1, No = 0)
3. **O - Observed apneas**: Has anyone observed you stop breathing or choking/gasping during sleep? (Yes = 1, No = 0)
4. **P - Pressure**: Do you have or are you being treated for high blood pressure? (Yes = 1, No = 0)
5. **B - BMI**: BMI > 35 kg/m²? (Yes = 1, No = 0)
6. **A - Age**: Age > 50 years? (Yes = 1, No = 0)
7. **N - Neck circumference**: Neck circumference > 40 cm? (Yes = 1, No = 0)
8. **G - Gender**: Male? (Yes = 1, No = 0)

Sum all points for the total score (0-8).

## Interpretation
- **0-2 points**: Low risk for OSA
- **3-4 points**: Intermediate risk for OSA
- **5-8 points**: High risk for OSA

A score of ≥3 suggests intermediate-to-high risk and warrants further evaluation with polysomnography or home sleep testing.

## References
- Chung F, et al. STOP questionnaire: a tool to screen patients for obstructive sleep apnea. Anesthesiology. 2008;108(5):812-821.
- Chung F, et al. Validation of the STOP-Bang Questionnaire as a Screening Tool for Obstructive Sleep Apnea. PLoS ONE. 2012;7(7):e39516.

## How to Run
bash
python STOP-BANG\ Score\ for\ Obstructive\ Sleep\ Apnea/scripts/main.py --patient_id <PATIENT_ID>
