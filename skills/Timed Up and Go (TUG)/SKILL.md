---
name: Timed Up and Go (TUG)
description: Assesses functional mobility, gait speed, balance, and fall risk by timing a patient rising from a chair, walking 3 meters, turning, returning, and sitting down.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: tug_time_seconds
    type: float
    description: Time in seconds to complete the TUG test
  - name: use_of_assistive_device
    type: string
    description: Whether an assistive device was used during the test
  - name: risk_category
    type: string
    description: Fall risk category based on TUG time (Normal, Increased Fall Risk, High Fall Risk)
---

# Timed Up and Go (TUG)

## Description
The Timed Up and Go (TUG) test is a simple, quick, and widely used clinical assessment of functional mobility and fall risk. It measures the time (in seconds) it takes a patient to stand up from a chair with armrests, walk 3 meters at a comfortable and safe pace, turn around, walk back to the chair, and sit down.

## Clinical Use Case
The TUG is used to:
- Screen community-dwelling older adults for fall risk
- Assess functional mobility and balance in a real-world sequence
- Monitor changes in mobility over time or after interventions
- Evaluate the effect of assistive devices on mobility

## Calculation Steps
1. Retrieve the TUG time from the patient's examination reports (search for keywords like 'Timed', 'rise/walk/turn/return/sit', 'TUG', or 'Up and Go' in exam_findings)
2. Extract the time in seconds
3. Note whether an assistive device was used
4. Classify fall risk based on established cutoffs:
   - **< 10 seconds**: Normal mobility, low fall risk
   - **10–14 seconds**: Borderline, intermediate fall risk (community-dwelling elderly)
   - **14–20 seconds**: Increased fall risk for community-dwelling older adults
   - **> 20 seconds**: High fall risk, significant mobility impairment

## Interpretation
| TUG Time | Category | Clinical Implication |
|----------|----------|---------------------|
| < 10 sec | Normal | Independent in basic transfer and gait activities; low fall risk |
| 10–14 sec | Borderline | Slight slowing; may indicate early decline; monitor closely |
| 14–20 sec | Increased Fall Risk | Meaningful mobility impairment; increased risk of falls; intervention recommended |
| > 20 sec | High Fall Risk | Severe mobility impairment; high fall risk; requires comprehensive intervention and possibly assistive device |

A TUG time ≥ 14 seconds in community-dwelling older adults has been shown to have high sensitivity and specificity for identifying individuals at increased risk of falls (Shumway-Cook et al., 2000).

## References
1. Podsiadlo D, Richardson S. The timed "Up & Go": a test of basic functional mobility for frail elderly persons. J Am Geriatr Soc. 1991;39(2):142-148.
2. Shumway-Cook A, Brauer S, Woollacott M. Predicting the probability for falls in community-dwelling older adults using the Timed Up & Go Test. Phys Ther. 2000;80(9):896-903.
3. Barry E, Galvin R, Keogh C, Horgan F, Fahey T. Is the Timed Up and Go test a useful predictor of risk of falls in community dwelling older adults: a systematic review and meta-analysis. BMC Geriatr. 2014;14:14.

## How to Run
bash
python "Timed Up and Go (TUG)/scripts/main.py" --patient_id <PATIENT_ID>
