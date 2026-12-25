---
name: Lansky Play-Performance Scale for Pediatric Functional Status
description: Uses parent description of child's activity to assess functional status and response to treatment in children <16 years old.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: lansky_score
    type: integer
    description: Lansky Play-Performance score from 0-100 (higher = better function)
  - name: functional_category
    type: string
    description: Text description of the corresponding Lansky functional level
---

# Lansky Play-Performance Scale for Pediatric Functional Status

## Description
The Lansky Play-Performance Scale is a functional status assessment tool designed for pediatric patients younger than 16 years. It uses parent/caregiver descriptions of the child's usual play activity as the index of functional performance, analogous to the Karnofsky Performance Scale used in adults.

## Clinical Use Case
- Assessing functional status in children with chronic illness, cancer, or nutritional concerns
- Tracking disease progression or response to treatment over time
- Determining eligibility for clinical trials
- Evaluating the real-world impact of nutritional or medical conditions on a child's daily activities
- Quantifying functional limitations when parents report decreased stamina or activity tolerance

## Calculation Steps
1. Retrieve patient demographics and clinical data from the EHR (diagnosis, vital signs, visit records)
2. Review diagnostic records for conditions affecting functional status (e.g., low weight-for-length, failure to thrive)
3. Assess clinical indicators of functional status:
   - Parent-reported activity level and stamina
   - Clinical observations of fatigue, reduced subcutaneous fat, or undernutrition
   - Diagnosis-related functional implications
4. Map clinical presentation to the Lansky scale categories:
   - **100**: Fully active, normal
   - **90**: Minor restrictions in strenuous physical activity
   - **80**: Active, but gets tired more quickly
   - **70**: Greater restriction of play and less time spent in play activity
   - **60**: Up and around, but active play minimal; keeps busy by being involved in quieter activities
   - **50**: Lying around much of the day, but gets dressed; no active playing, participates in all quiet play and activities
   - **40**: Mainly in bed; participates in quiet activities
   - **30**: Bedbound; needing assistance even for quiet play
   - **20**: Sleeping often; play entirely limited to very passive activities
   - **10**: Doesn't play; does not get out of bed
   - **0**: Unresponsive
5. Assign the Lansky score based on the best-matching category

## Interpretation
- **80-100**: Mild to no functional impairment; child is active with varying degrees of limitation
- **60-70**: Moderate functional impairment; play activity is noticeably restricted
- **40-50**: Severe functional impairment; child is predominantly sedentary or bedbound
- **0-30**: Very severe impairment; child is essentially non-functional

A score of 80 indicates the child is active but fatigues more quickly than peers, which may suggest early nutritional or cardiopulmonary compromise warranting further evaluation.

## References
- Lansky SB, List MA, Lansky LL, et al. The measurement of performance in childhood cancer patients. Cancer. 1987;60(7):1651-1656.
- MDCalc: Lansky Play-Performance Scale for Pediatric Functional Status. https://www.mdcalc.com/calc/3176/lansky-play-performance-scale-pediatric-functional-status

## How to Run
bash
python "Lansky Play-Performance Scale for Pediatric Functional Status/scripts/main.py" --patient_id <PATIENT_ID>
