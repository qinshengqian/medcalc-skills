---
name: Pediatric Respiratory Assessment Measure (PRAM) for Asthma Exacerbation Severity
description: Assesses severity of acute asthma exacerbation in children aged 3-17 years based on oxygen saturation, suprasternal retractions, scalene muscle contraction, air entry, and wheezing.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to query the EHR database for clinical data.
outputs:
  - name: pram_score
    type: integer
    description: Total PRAM score (0-12), with higher scores indicating greater asthma exacerbation severity.
  - name: spo2_score
    type: integer
    description: Oxygen saturation component score (0-2).
  - name: suprasternal_retractions_score
    type: integer
    description: Suprasternal retractions component score (0 or 2).
  - name: scalene_contraction_score
    type: integer
    description: Scalene muscle contraction component score (0 or 2).
  - name: air_entry_score
    type: integer
    description: Air entry component score (0-3).
  - name: wheezing_score
    type: integer
    description: Wheezing component score (0-3).
  - name: severity_category
    type: string
    description: Severity classification based on PRAM score (Mild, Moderate, Severe).
---

# Pediatric Respiratory Assessment Measure (PRAM) for Asthma Exacerbation Severity

## Description
The Pediatric Respiratory Assessment Measure (PRAM) is a validated clinical tool that assesses the severity of acute asthma exacerbations in children aged 3-17 years. It evaluates five clinical parameters: oxygen saturation, suprasternal retractions, scalene muscle contraction, air entry (breath sounds), and wheezing. The PRAM score is widely used in emergency departments and inpatient settings to standardize asthma severity assessment and guide treatment decisions.

## Clinical Use Case
PRAM is used in the emergency department or inpatient setting to:
- Objectively assess asthma exacerbation severity at presentation
- Reassess response to treatment after bronchodilator and steroid therapy
- Guide disposition decisions (discharge vs. admission vs. ICU)
- Determine need for escalation of therapy
- Track clinical trends over time

## Calculation Steps
PRAM is calculated by summing scores from five components:

### 1. Oxygen Saturation (SpO2) on Room Air (0-2 points)
- 0 = ≥95%
- 1 = 92-94%
- 2 = <92%

### 2. Suprasternal Retractions (0 or 2 points)
- 0 = Absent
- 2 = Present

### 3. Scalene Muscle Contraction (0 or 2 points)
- 0 = Absent
- 2 = Present

### 4. Air Entry (0-3 points)
- 0 = Normal
- 1 = Decreased at bases
- 2 = Decreased at bases and apices
- 3 = Minimal or absent

### 5. Wheezing (0-3 points)
- 0 = Absent
- 1 = Expiratory only
- 2 = Inspiratory (± expiratory)
- 3 = Audible without stethoscope or silent chest (minimal or no air entry)

### Total Score
Sum of all five components: range 0-12

## Interpretation
- **0-3 points (Mild)**: Mild exacerbation; standard therapy with inhaled bronchodilator may suffice; consider discharge with outpatient follow-up
- **4-7 points (Moderate)**: Moderate exacerbation; requires aggressive bronchodilator therapy and systemic corticosteroids; likely requires continued ED treatment or observation; admission consideration
- **8-12 points (Severe)**: Severe exacerbation; high risk for clinical deterioration; strongly consider admission; may require ICU-level care; consider continuous bronchodilator therapy and adjunctive treatments

## References
- Chalut D, Ducharme F, Davis G. The Preschool Respiratory Assessment Measure (PRAM): A responsive index of acute asthma severity. J Pediatr. 2000;137(6):762-768.
- Ducharme F, Chalut D, Plotnick L, et al. The Pediatric Respiratory Assessment Measure: A valid clinical score for assessing acute asthma severity from toddlers to teenagers. J Pediatr. 2008;152(4):476-480.
- MDCalc: Pediatric Respiratory Assessment Measure (PRAM) Score. https://www.mdcalc.com/calc/10444/pediatric-respiratory-assessment-measure-pram-score

## How to Run
bash
python "Pediatric Respiratory Assessment Measure (PRAM) for Asthma Exacerbation Severity/scripts/main.py" --patient_id <PATIENT_ID>


Replace `<PATIENT_ID>` with the actual patient identifier (e.g., P000883_42ba860d).