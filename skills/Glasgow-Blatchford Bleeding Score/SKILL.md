---
name: Glasgow-Blatchford Bleeding Score (GBS)
description: Risk stratification tool for patients with acute upper gastrointestinal bleeding to determine need for hospitalization and intervention.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: gbs_score
    type: integer
    description: Total Glasgow-Blatchford Bleeding Score (0-23)
  - name: risk_level
    type: string
    description: Risk stratification (low risk for outpatient vs high risk requiring admission)
  - name: recommendation
    type: string
    description: Disposition recommendation based on the score
---

# Glasgow-Blatchford Bleeding Score (GBS)

## Description
The Glasgow-Blatchford Bleeding Score (GBS) is a pre-endoscopic risk stratification tool for patients presenting with acute upper gastrointestinal bleeding (UGIB). It uses clinical and laboratory variables to identify patients at low risk who may be safely discharged for outpatient management versus those requiring hospitalization and urgent intervention.

## Clinical Use Case
- Used at initial presentation of suspected acute upper GI bleeding
- Helps determine need for hospitalization vs safe outpatient management
- A score of 0 indicates low risk for needing intervention and may warrant outpatient management
- Scores ≥1 suggest need for inpatient admission
- Higher scores correlate with greater risk of requiring intervention (transfusion, endoscopy, surgery)

## Calculation Steps
The GBS is calculated by summing points across 8 components:

### BUN (mg/dL)
- <18.2: 0 points
- 18.2 to <22.4: 2 points
- 22.4 to <28: 3 points
- 28 to <70: 4 points
- ≥70: 6 points

### Hemoglobin (g/dL) - Males
- ≥13.0: 0 points
- 12.0 to <13.0: 1 point
- 10.0 to <12.0: 3 points
- <10.0: 6 points

### Hemoglobin (g/dL) - Females
- ≥12.0: 0 points
- 10.0 to <12.0: 1 point
- <10.0: 6 points

### Systolic Blood Pressure (mmHg)
- ≥110: 0 points
- 100 to <110: 1 point
- <100: 2 points
- <90: 3 points

### Heart Rate (beats/min)
- <100: 0 points
- ≥100: 1 point

### Melena
- Absent: 0 points
- Present: 1 point

### Syncope
- Absent: 0 points
- Present: 2 points

### Hepatic Disease (history of cirrhosis or chronic liver disease)
- No: 0 points
- Yes: 2 points

### Cardiac Failure (history of congestive heart failure)
- No: 0 points
- Yes: 2 points

## Interpretation
- **Score 0**: Low risk; consider outpatient management with follow-up
- **Score 1-3**: Moderate risk; may require admission for observation
- **Score 4-6**: High risk; admission and early endoscopy recommended
- **Score 7-23**: Very high risk; urgent admission, resuscitation, and emergent endoscopy required

## How to Run
bash
python "Glasgow-Blatchford Bleeding Score/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Blatchford O, Murray WR, Blatchford M. A risk score to predict need for treatment for upper-gastrointestinal haemorrhage. Lancet. 2000;356(9238):1318-1321.
- Stanley AJ, et al. Comparison of risk scoring systems for patients presenting with upper gastrointestinal bleeding: international multicentre prospective study. BMJ. 2017;356:i6432.
