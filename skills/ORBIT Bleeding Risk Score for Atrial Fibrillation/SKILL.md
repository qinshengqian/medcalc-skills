---
name: ORBIT Bleeding Risk Score for Atrial Fibrillation
description: Estimates major bleeding risk in patients with atrial fibrillation on anticoagulation
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR database
outputs:
  - name: orbit_score
    type: integer
    description: Total ORBIT score (0-8)
  - name: risk_category
    type: string
    description: Bleeding risk category (Low, Intermediate, High)
  - name: annual_bleeding_risk
    type: string
    description: Estimated annual major bleeding risk
---

# ORBIT Bleeding Risk Score for Atrial Fibrillation

## Description
The ORBIT (Outcomes Registry for Better Informed Treatment of Atrial Fibrillation) score estimates the risk of major bleeding in patients with atrial fibrillation who are receiving anticoagulation therapy. It was developed from a large, community-based AF registry and validated in the ARISTOTLE trial population.

## Clinical Use Case
Use this score to assess bleeding risk in patients with atrial fibrillation when making decisions about anticoagulation therapy. It is particularly useful for cross-checking HAS-BLED results, as ORBIT places more weight on prior bleeding events and anemia.

## Calculation Steps
The ORBIT score consists of 5 components:

| Component | Points |
|-----------|--------|
| Age ≥75 years | 2 |
| Reduced Hemoglobin (Hb <13 g/dL men, <12 g/dL women) OR Hematocrit <36% | 2 |
| Bleeding History (prior hospitalization or transfusion for bleeding, or bleeding in critical area) | 2 |
| Insufficient Kidney Function (eGFR <60 mL/min/1.73m² or Cr >2.0 mg/dL) | 1 |
| Treatment with Antiplatelet agent | 1 |

**Total Score Range: 0-8**

## Interpretation

| Score | Risk Category | Annual Major Bleeding Risk |
|-------|---------------|---------------------------|
| 0-2 | Low | ~1.5% |
| 3 | Intermediate | ~3.2% |
| 4-8 | High | ~5.7% |

## References
- O'Brien EC et al. The ORBIT bleeding score: a simple bedside score to assess bleeding risk in atrial fibrillation. Eur Heart J. 2015;36(46):3258-3264.
- Developed and validated in the ORBIT-AF registry and ARISTOTLE trial.

## How to Run
bash
python "ORBIT Bleeding Risk Score for Atrial Fibrillation/scripts/main.py" --patient_id <PATIENT_ID>
