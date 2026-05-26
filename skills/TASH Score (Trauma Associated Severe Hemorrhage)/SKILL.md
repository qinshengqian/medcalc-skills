---
name: TASH Score (Trauma Associated Severe Hemorrhage)
description: Predicts the need for massive transfusion based on clinical and laboratory data in trauma patients
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: tash_score
    type: integer
    description: Total TASH Score (0-31), higher scores indicate greater need for massive transfusion
  - name: risk_level
    type: string
    description: Risk categorization for massive transfusion (Low/Moderate/High/Very High)
  - name: probability_mt
    type: string
    description: Estimated probability of requiring massive transfusion
---

# TASH Score (Trauma Associated Severe Hemorrhage)

## Description
The Trauma Associated Severe Hemorrhage (TASH) Score is a validated scoring system derived from a database of over 35,000 German trauma patients. It predicts the probability of requiring massive transfusion (≥10 units of packed red blood cells within 24 hours) in multiple trauma patients using a combination of clinical and laboratory parameters.

## Clinical Use Case
The TASH Score should be calculated early in the evaluation of trauma patients at risk for severe hemorrhage. It is particularly useful when:
- A trauma patient presents with signs of hemorrhagic shock
- Deciding whether to activate a massive transfusion protocol (MTP)
- Triage and resource allocation for trauma patients
- The score does NOT indicate whether patients should receive blood, only whether they should receive blood through a massive transfusion protocol

## Calculation Steps
The TASH Score is calculated by summing points from 8 variables:

1. **Sex**: Male = +1, Female = 0
2. **Hemoglobin (g/dL)**:
   - < 7 → +8
   - < 9 → +6
   - < 10 → +4
   - < 11 → +3
   - < 12 → +2
   - ≥ 12 → 0
3. **Base Excess (mmol/L)**:
   - < -10 → +4
   - < -6 → +3
   - < -2 → +1
   - ≥ -2 → 0
4. **Systolic Blood Pressure (mm Hg)**:
   - < 100 → +4
   - < 120 → +1
   - ≥ 120 → 0
5. **Heart Rate (bpm)**:
   - > 120 → +2
   - ≤ 120 → 0
6. **Positive FAST for Intra-Abdominal Fluid**: Yes = +3, No = 0
7. **Clinically Unstable Pelvic Fracture**: Yes = +6, No = 0
8. **Open or Dislocated Femur Fracture**: Yes = +3, No = 0

## Interpretation
- **Score 0-7**: Low risk (~5% probability of MT)
- **Score 8-11**: Moderate risk (~10-20% probability of MT)
- **Score 12-15**: High risk (~30-50% probability of MT)
- **Score ≥16**: Very high risk (~50-90%+ probability of MT), strongly consider MTP activation

Common thresholds for MTP activation:
- TASH ≥16: High sensitivity threshold
- TASH ≥18: More specific threshold

## How to Run
bash
python "TASH Score (Trauma Associated Severe Hemorrhage)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Yücel N, Lefering R, Maegele M, et al. Trauma Associated Severe Hemorrhage (TASH)-Score: probability of mass transfusion as surrogate for life threatening hemorrhage after multiple trauma. J Trauma. 2006;60(6):1228-1236.
- Maegele M, Lefering R, Wafaisade A, et al. Revalidation and update of the TASH-Score. Scand J Trauma Resusc Emerg Med. 2011;19:40.