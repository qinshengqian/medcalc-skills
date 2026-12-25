---
name: Exercise Capacity (METs)
description: Estimates metabolic equivalents (METs) from treadmill speed and incline using the ACSM metabolic equation for walking, to assess perioperative functional capacity.
inputs:
  - name: speed_mph
    type: float
    description: Treadmill walking speed in miles per hour
  - name: grade_percent
    type: float
    description: Treadmill incline grade as a percentage (e.g., 8 for 8%)
outputs:
  - name: vo2_ml_kg_min
    type: float
    description: Estimated oxygen consumption in mL/kg/min
  - name: mets
    type: float
    description: Estimated metabolic equivalents (VO2 / 3.5)
  - name: functional_capacity_category
    type: string
    description: Category of functional capacity based on METs value
---

# Exercise Capacity (METs)

## Description
This calculator estimates metabolic equivalents (METs) from reported treadmill exercise tolerance using the American College of Sports Medicine (ACSM) metabolic equation for walking. It is used to assess functional capacity for both perioperative risk stratification and exercise prescription. When explicit treadmill speed/grade parameters are unavailable, the calculator can estimate METs from clinical descriptors (e.g., "mild exercise") and hemodynamic responses mapped to standard Bruce Protocol stages.

## Clinical Use Case
Per the 2014 ACC/AHA Perioperative Guideline, patients with adequate functional capacity (≥4 METs) generally do not require further cardiac testing before non-cardiac surgery, even in the presence of clinical risk factors. This calculator also informs exercise prescription by establishing baseline functional capacity and guiding intensity recommendations.

## Data Input Hierarchy
The calculator attempts to obtain treadmill parameters in the following order:
1. **Command-line override** (--speed_mph, --grade_percent)
2. **Explicit parameters from EHR** (e.g., "3.0 mph at 8% grade" or Bruce Stage references)
3. **Clinical context estimation** from exercise intensity descriptors:
   - "Mild/light exercise" → Bruce Stage 1 (1.7 mph, 10% grade)
   - "Moderate exercise" → Bruce Stage 2 (2.5 mph, 12% grade)
   - "Vigorous/heavy exercise" → Bruce Stage 3 (3.4 mph, 14% grade)
4. **Hemodynamic response fallback** (SBP rise during exercise)

## Calculation Steps
1. **Convert speed from mph to m/min**: speed_m_min = speed_mph × 26.8
2. **Convert grade percentage to decimal**: grade_decimal = grade_percent / 100
3. **Apply ACSM walking equation**:
   VO2 (mL/kg/min) = (0.1 × speed_m_min) + (1.8 × speed_m_min × grade_decimal) + 3.5
   - 0.1 × speed: oxygen cost of horizontal walking
   - 1.8 × speed × grade: oxygen cost of vertical (incline) walking
   - 3.5: resting oxygen consumption
4. **Calculate METs**: METs = VO2 / 3.5
5. **Categorize functional capacity**:
   - < 4 METs: Poor (additional cardiac workup may be warranted)
   - 4–7 METs: Moderate (generally adequate for surgery)
   - 7–10 METs: Good
   - > 10 METs: Excellent

## Interpretation
- **≥4 METs**: Adequate functional capacity; proceed with surgery without additional cardiac testing per ACC/AHA guidelines.
- **<4 METs**: Poor functional capacity; consider further cardiac evaluation (e.g., pharmacologic stress testing) especially if clinical risk factors are present.
- **4–7 METs**: Moderate capacity; sufficient for most surgeries but consider risk factor burden.
- **>7 METs**: Good-to-excellent capacity; low perioperative cardiac risk.

## How to Run
bash
python "Exercise Capacity (METs)/scripts/main.py" --patient_id <PATIENT_ID>


With explicit treadmill parameters:
bash
python "Exercise Capacity (METs)/scripts/main.py" --patient_id <PATIENT_ID> --speed_mph 2.5 --grade_percent 12.0



## References
- American College of Sports Medicine. ACSM's Guidelines for Exercise Testing and Prescription. 10th ed. 2018.
- Fleisher LA, et al. 2014 ACC/AHA Guideline on Perioperative Cardiovascular Evaluation and Management of Patients Undergoing Noncardiac Surgery. Circulation. 2014;130(24):e278-e333.