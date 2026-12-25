---
name: British Columbia PCI risk score
description: Estimate 30-day mortality after percutaneous coronary intervention (PCI) using the BC-PCI risk score derived from the British Columbia Cardiac Registry.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: total_score
    type: integer
    description: The BC-PCI risk score (sum of all component points)
  - name: mortality_risk_percent
    type: float
    description: Estimated 30-day mortality risk in percent
---

# British Columbia PCI Risk Score

## Description
The British Columbia PCI (BC-PCI) risk score is a validated clinical prediction model that estimates 30-day mortality after percutaneous coronary intervention. It was derived from the British Columbia Cardiac Registry (BCCR) and has been independently validated in multiple cohorts.

## Clinical Use Case
This score is used to risk-stratify patients undergoing PCI to estimate their short-term (30-day) mortality risk. It helps guide decisions about:
- Intensity of post-procedural monitoring (ICU vs. step-down)
- Prognostic counseling for patients and families
- Resource allocation and care planning

## Calculation Steps
The BC-PCI risk score is computed by summing points across 10 clinical variables:

| Variable | Category | Points |
|---|---|---|
| **Age** | <55 years | 0 |
| | 55-64 years | 4 |
| | 65-74 years | 8 |
| | ≥75 years | 12 |
| **Gender** | Male | 0 |
| | Female | 1 |
| **Emergency** | Elective | 0 |
| | Urgent | 1 |
| | Emergency | 2 |
| **Left Main Disease** | None | 0 |
| | Protected | 2 |
| | Unprotected | 4 |
| **Triple-Vessel Disease** | No | 0 |
| | Yes | 2 |
| **LVEF** | >50% | 0 |
| | 35-49% | 3 |
| | <35% | 6 |
| **NYHA Class** | I | 0 |
| | II | 2 |
| | III | 4 |
| | IV | 6 |
| **Critical Pre-procedural State** | No | 0 |
| | Yes | 6 |
| **Indication** | Stable angina | 0 |
| | Unstable angina | 1 |
| | MI with Killip I | 2 |
| | MI with Killip II-IV | 4 |
| **Dialysis or Creatinine >2.2 mg/dL** | No | 0 |
| | Yes | 3 |

**Critical Pre-procedural State** is defined as: cardiogenic shock, acute pulmonary edema, ventricular arrhythmias, or hemodynamic instability requiring inotropic or mechanical support.

### 30-Day Mortality Risk by Score
| Score Range | Estimated 30-Day Mortality |
|---|---|
| 0-1 | 0.2% |
| 2-3 | 0.5% |
| 4 | 1.0% |
| 5 | 1.5% |
| 6 | 2.0% |
| 7 | 3.0% |
| 8 | 4.0% |
| 9 | 5.0% |
| 10 | 7.0% |
| 11-12 | 9.0% |
| 13-15 | 12.0% |
| ≥16 | 18.0% |

## Interpretation
- **Low risk (score 0-5):** 30-day mortality ≤1.5%; standard post-PCI monitoring may be appropriate
- **Intermediate risk (score 6-10):** 30-day mortality 2-7%; consider enhanced monitoring in step-down or ICU setting
- **High risk (score ≥11):** 30-day mortality ≥9%; ICU-level care with hemodynamic monitoring; consider availability of mechanical circulatory support

## How to Run
bash
python "British Columbia PCI risk score/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Hamburger JN et al. Percutaneous coronary intervention and 30-day mortality: The British Columbia PCI risk score. Catheterization and Cardiovascular Interventions. 2009;74(3):377-385.
2. Khurana R et al. Independent U.S. Validation of the British Columbia PCI Risk Score. JACC. 2010.