---
name: Duke Activity Status Index (DASI)
description: Estimates functional capacity using a 12-item self-administered questionnaire, calculating a DASI score, estimated VO2 peak, and METs to assess perioperative risk.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: dasi_score
    type: float
    description: Total DASI score (range 0-58.2), higher scores indicate better functional capacity
  - name: vo2_peak
    type: float
    description: Estimated peak oxygen uptake in mL/kg/min (VO2peak = 0.43 × DASI + 9.6)
  - name: mets_estimate
    type: float
    description: Estimated metabolic equivalents (METs = VO2peak / 3.5)
  - name: risk_level
    type: string
    description: Perioperative risk interpretation based on DASI score (≥34 = lower risk, <34 = increased risk)
---

# Duke Activity Status Index (DASI)

## Description
The Duke Activity Status Index (DASI) is a validated 12-item self-administered questionnaire that estimates functional capacity by quantifying a patient's ability to perform common daily activities. It provides a surrogate measure of peak oxygen uptake (VO2 max) and metabolic equivalents (METs), which are typically measured through cardiopulmonary exercise testing (CPET).

## Clinical Use Case
- **Preoperative cardiac risk assessment**: DASI is used to estimate functional capacity as part of preoperative evaluation for non-cardiac surgery.
- A DASI score ≥34 suggests adequate functional capacity and lower perioperative risk.
- A DASI score <34 indicates diminished functional capacity and is associated with increased perioperative risk, warranting further cardiac evaluation or risk stratification.
- Particularly useful when formal exercise stress testing is unavailable or impractical.

## Calculation Steps
1. Retrieve the patient's admission record from the EHR to extract functional status information.
2. Parse the clinical narrative (present_illness, document_content) for descriptions of the patient's activity capabilities.
3. Map the patient's reported activities to the 12 DASI items:
   - Take care of self (eating, dressing, bathing, using the toilet): **2.75 points**
   - Walk indoors: **1.75 points**
   - Walk 1–2 blocks on level ground: **2.75 points**
   - Climb a flight of stairs or walk up a hill: **5.5 points**
   - Run a short distance: **8.0 points**
   - Do light work around the house (dusting, washing dishes): **2.7 points**
   - Do moderate work around the house (vacuuming, sweeping, carrying groceries): **3.5 points**
   - Do heavy work around the house (scrubbing floors, moving heavy furniture): **8.0 points**
   - Do yardwork (raking, weeding, pushing a power mower): **4.5 points**
   - Have sexual relations: **5.25 points**
   - Participate in moderate recreational activities (golf, bowling, dancing, doubles tennis): **6.0 points**
   - Participate in strenuous sports (swimming, singles tennis, basketball, skiing): **7.5 points**
4. Sum the points for all "Yes" responses to obtain the DASI score (maximum 58.2).
5. Calculate estimated VO2 peak: **VO2peak = 0.43 × DASI + 9.6**
6. Calculate estimated METs: **METs = VO2peak / 3.5**
7. Interpret the score:
   - DASI ≥34: Lower perioperative risk
   - DASI <34: Increased perioperative risk

## Interpretation
| DASI Score | VO2 Peak (mL/kg/min) | METs | Perioperative Risk |
|------------|----------------------|------|--------------------|
| ≥34        | ≥24.2                | ≥6.9 | Lower risk         |
| <34        | <24.2                | <6.9 | Increased risk     |

A DASI score <34 suggests the patient may not have adequate functional capacity (equivalent to <4 METs) for major surgery and further cardiac testing (e.g., pharmacologic stress test) should be considered.

## How to Run
bash
python "Duke Activity Status Index (DASI)/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Hlatky MA, Boineau RE, Higginbotham MB, et al. A brief self-administered questionnaire to determine functional capacity (the Duke Activity Status Index). Am J Cardiol. 1989;64(10):651-654.
2. Wijeysundera DN, Pearse RM, Shulman MA, et al. Assessment of functional capacity before major non-cardiac surgery: an international prospective cohort study. Lancet. 2018;391(10140):2631-2640.
3. Fleisher LA, Fleischmann KE, Auerbach AD, et al. 2014 ACC/AHA guideline on perioperative cardiovascular evaluation and management of patients undergoing noncardiac surgery. J Am Coll Cardiol. 2014;64(21):e77-e137.