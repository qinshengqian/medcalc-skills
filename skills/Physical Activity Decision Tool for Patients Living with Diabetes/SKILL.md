---
name: Physical Activity Decision Tool for Patients Living with Diabetes
description: Assess a patient's physical ability and level of motivation to start and/or progress through a physical activity program, based on the 2018 Diabetes Canada Clinical Practice Guidelines.
inputs:
  - name: angina
    type: boolean
    description: Whether the patient currently has symptoms of angina that would limit participation in physical activity (e.g., chest pain or severe pressure on physical exertion).
  - name: mvpa_days_per_week
    type: integer
    description: Number of days per week the patient engages in moderate-to-vigorous intensity physical activity (MVPA).
  - name: mvpa_minutes_per_day
    type: integer
    description: Number of minutes per day of moderate-to-vigorous intensity physical activity on active days.
  - name: resistance_days_per_week
    type: integer
    description: Number of days per week the patient engages in resistance training.
outputs:
  - name: recommendation
    type: string
    description: The physical activity recommendation based on the patient's current activity level and angina status.
---

# Physical Activity Decision Tool for Patients Living with Diabetes

## Description
This tool assesses a patient's physical ability and readiness to start and/or progress through a physical activity program. It is based on the 2018 Diabetes Canada Clinical Practice Guidelines for the Prevention and Management of Diabetes.

Physical activity can help people with diabetes achieve a variety of goals, including increased cardiorespiratory fitness, increased vigour, improved glycemic control, decreased insulin resistance, improved lipid profile, blood pressure reduction, and maintenance of weight loss.

## Clinical Use Case
Use this tool when counseling a patient with diabetes on initiating or advancing a physical activity regimen. It helps determine whether the patient needs medical clearance (angina screening), is ready to start activity from a sedentary baseline, or should progress toward meeting guideline-recommended activity levels.

## Calculation Steps
1. **Angina Screening**: If the patient has symptoms of angina (chest pain or severe pressure on exertion), refer to a physician for an exercise stress test before initiating or increasing physical activity.
2. **Aerobic Activity Assessment**: Determine if the patient meets the guideline of ≥3 days/week and ≥30 minutes/day of moderate-to-vigorous physical activity (MVPA).
3. **Resistance Training Assessment**: Determine if the patient meets the guideline of ≥2 days/week of resistance training.
4. **Recommendation Logic**:
   - If angina present → Refer for exercise stress test
   - If both aerobic and resistance guidelines met → Maintain and progress as tolerated
   - If aerobic met but resistance not met → Add resistance training 2-3 days/week
   - If neither met and no resistance training → Initiate aerobic activity (start 3 days/week, 10-min bouts, build to 30 min/day) and add resistance training when able
   - If aerobic not met but some resistance training → Focus on increasing aerobic activity while maintaining resistance training

## Interpretation
- **Guideline targets**: Minimum 150 minutes/week of moderate-to-vigorous aerobic exercise spread over ≥3 days with no more than 2 consecutive days without exercise, plus resistance exercise at least 2 (preferably 3) times per week.
- **Sedentary patients**: Should start with short bouts (10 minutes) of low-to-moderate intensity activity and gradually progress.
- **Patients on insulin**: Should monitor blood glucose before and after exercise, and be counseled on hypoglycemia prevention strategies.

## References
- Sigal RJ, et al. Physical Activity and Diabetes. Canadian Journal of Diabetes 2018; 42 Suppl 1: S54-S63.
- Diabetes Canada Clinical Practice Guidelines Expert Committee. Diabetes Canada 2018 Clinical Practice Guidelines for the Prevention and Management of Diabetes in Canada. Can J Diabetes 2018;42(Suppl 1):S1-S325.

## How to Run
bash
python "Physical Activity Decision Tool for Patients Living with Diabetes/scripts/main.py" --patient_id <PATIENT_ID>
