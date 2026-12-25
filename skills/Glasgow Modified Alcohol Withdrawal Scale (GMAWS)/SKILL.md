---
name: Glasgow Modified Alcohol Withdrawal Scale (GMAWS)
description: Assesses and monitors severity of alcohol withdrawal symptoms using 5 observable/assessable domains; designed for nursing-driven inpatient monitoring with clear action thresholds.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to query the EHR database for clinical observations
outputs:
  - name: gmaws_total
    type: integer
    description: Total GMAWS score (0-10)
  - name: tremor_score
    type: integer
    description: Score for tremor (0-2)
  - name: sweating_score
    type: integer
    description: Score for sweating (0-2)
  - name: hallucinations_score
    type: integer
    description: Score for hallucinations (0-2)
  - name: orientation_score
    type: integer
    description: Score for orientation (0-2)
  - name: agitation_score
    type: integer
    description: Score for agitation (0-2)
  - name: risk_category
    type: string
    description: Risk category based on total score (minimal, moderate, severe)
  - name: recommended_medication
    type: string
    description: Recommended benzodiazepine based on score
  - name: reassessment_interval
    type: string
    description: Recommended reassessment interval based on score
---

# Glasgow Modified Alcohol Withdrawal Scale (GMAWS)

## Description
The Glasgow Modified Alcohol Withdrawal Scale (GMAWS) is a validated, nursing-friendly tool that assesses and monitors the severity of alcohol withdrawal symptoms. It evaluates 5 domains: tremor, sweating, hallucinations, orientation, and agitation. Each domain is scored 0-2, yielding a total score of 0-10. GMAWS is specifically designed for ongoing inpatient monitoring by nursing staff and provides clear action thresholds for benzodiazepine administration and reassessment intervals.

## Clinical Use Case
GMAWS is used for:
- Ongoing inpatient monitoring of alcohol withdrawal on the ward
- Nursing-driven assessment at regular intervals
- Guiding symptom-triggered benzodiazepine dosing
- Tracking whether the patient is improving, holding steady, or deteriorating
- Situations where a straightforward, standardized scoring tool is needed for floor nurses

**Important:** Do not use if the patient is intoxicated; must be at least 8 hours since last drink.

## Calculation Steps

### Domain Scoring

1. **Tremor** (0-2):
   - 0 = None
   - 1 = Present with arms extended
   - 2 = Present with arms at rest

2. **Sweating** (0-2):
   - 0 = None
   - 1 = Moist skin
   - 2 = Drenching sweat

3. **Hallucinations** (0-2):
   - 0 = None
   - 1 = Uncertain, or patient reports but not distressed
   - 2 = Present and distressed

4. **Orientation** (0-2):
   - 0 = Orientated
   - 1 = Uncertain or disoriented in one domain
   - 2 = Disoriented in ≥2 domains

5. **Agitation** (0-2):
   - 0 = None
   - 1 = Anxious/restless
   - 2 = Distressed or pacing

### Total Score = Sum of all 5 domain scores (range 0-10)

## Interpretation

| GMAWS Score | Risk Category | Recommended Medication | Reassessment Interval |
|-------------|---------------|----------------------|----------------------|
| 0 | Minimal | No benzodiazepine | Reassess in 2 hours |
| 1-3 | Moderate | Diazepam 10 mg PO/IV ×1 (Alt: Lorazepam 2 mg) | Reassess in 2 hours |
| 4-8 | Severe | Diazepam 20 mg PO/IV ×1 (Alt: Lorazepam 4 mg) | Reassess in 1 hour |
| 9-10 | Very Severe | Diazepam 20 mg PO/IV ×1 (Alt: Lorazepam 4 mg) | Reassess in 1 hour |

### Critical Actions - Escalate care if:
- GMAWS ≥8 for more than 1 hour
- Heart rate >140 or <50 bpm
- Systolic blood pressure >180 mmHg or <90 mmHg
- Seizures
- Respiratory rate ≤12/min or signs of hypoventilation
- Decreased level of consciousness or airway compromise
- Urine output <0.5 mL/kg/hr
- Significant comorbid CNS, cardiac, or respiratory conditions
- Inadequate response to repeated benzodiazepine doses

## How to Run
bash
python "Glasgow Modified Alcohol Withdrawal Scale (GMAWS)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Schonewald B. Glasgow Modified Alcohol Withdrawal Scale (GMAWS). MDCalc.
- Holzman SB, et al. AST: A simplified 3-item tool for managing alcohol withdrawal. J Addict Med. 2016.
- Davidson E, et al. Compliance with Glasgow Modified Alcohol Withdrawal Scale. Int J Pharm Pract. 2023.