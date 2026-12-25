---
name: Pediatric Asthma Severity Score (PASS) for Asthma Exacerbation Severity
description: Determines severity of pediatric asthma exacerbation based on physical exam findings (wheezing, work of breathing, prolongation of expiration).
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to query the EHR database for clinical data.
outputs:
  - name: pass_score
    type: integer
    description: Total PASS score (0-6), with higher scores indicating greater asthma exacerbation severity.
  - name: wheezing_score
    type: integer
    description: Wheezing component score (0-2).
  - name: work_of_breathing_score
    type: integer
    description: Work of breathing component score (0-2).
  - name: prolongation_of_expiration_score
    type: integer
    description: Prolongation of expiration component score (0-2).
  - name: severity_category
    type: string
    description: Severity classification based on PASS score.
---

# Pediatric Asthma Severity Score (PASS) for Asthma Exacerbation Severity

## Description
The Pediatric Asthma Severity Score (PASS) is a validated clinical tool that determines the severity of pediatric asthma exacerbations based on three physical exam findings: wheezing, work of breathing (accessory muscle use/retractions), and prolongation of expiration. It is applicable to pediatric patients aged 1-18 years.

## Clinical Use Case
PASS is used in the emergency department or inpatient setting to:
- Objectively assess asthma exacerbation severity at presentation
- Reassess response to treatment after bronchodilator and steroid therapy
- Guide disposition decisions (discharge vs. admission)
- Track clinical trends over time

## Calculation Steps
PASS is calculated by summing scores from three components:

### 1. Wheezing (0-2 points)
- 0 = None or mild wheezing
- 1 = Moderate wheezing
- 2 = Severe wheezing or absent due to poor air movement

### 2. Work of Breathing (0-2 points)
- 0 = Normal or mildly diminished use of accessory muscles/retractions
- 1 = Moderate use of accessory muscles/retractions
- 2 = Severe use of accessory muscles/retractions

### 3. Prolongation of Expiration (0-2 points)
- 0 = Normal or mildly prolonged expiration (I:E ratio)
- 1 = Moderately prolonged expiration
- 2 = Severely prolonged expiration

### Total Score
Sum of all three components: range 0-6

## Interpretation
- **0 points**: Mild — asthma may be treatable as outpatient; consider discharge
- **1-2 points**: Mild-to-moderate — continued observation and treatment; may be dischargeable with improvement
- **3-4 points**: Moderate — likely requires continued ED treatment; admission consideration
- **5-6 points**: Severe — high risk for clinical deterioration; strongly consider admission or escalation of care

The PASS score works best when done initially and after treatment to show a trend.

## References
- Gorelick MH, Stevens MW, Schultz TR, Scribano PV. Performance of a novel clinical score, the Pediatric Asthma Severity Score (PASS), in the evaluation of acute asthma. Acad Emerg Med. 2004;11(1):10-18.
- MDCalc: Pediatric Asthma Severity Score (PASS) for Asthma Exacerbation Severity. https://www.mdcalc.com/calc/3383/pediatric-asthma-severity-score-pass-asthma-exacerbation-severity

## How to Run
bash
python "Pediatric Asthma Severity Score (PASS) for Asthma Exacerbation Severity/scripts/main.py" --patient_id <PATIENT_ID>

Replace `<PATIENT_ID>` with the actual patient identifier (e.g., P000885_67061e05).