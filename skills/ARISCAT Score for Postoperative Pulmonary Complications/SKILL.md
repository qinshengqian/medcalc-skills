---
name: ARISCAT Score for Postoperative Pulmonary Complications
description: Assesses risk of postoperative pulmonary complications (PPC) based on patient and surgical factors
inputs:
  - name: age
    type: integer
    description: Patient age in years
  - name: preoperative_spo2
    type: integer
    description: Preoperative oxygen saturation percentage on room air
  - name: respiratory_infection_last_month
    type: boolean
    description: Whether patient had a respiratory infection in the last month
  - name: preoperative_hemoglobin
    type: float
    description: Preoperative hemoglobin level in g/dL
  - name: surgical_site
    type: string
    description: Surgical site - peripheral, upper_abdominal, or intrathoracic
  - name: surgery_duration_hours
    type: float
    description: Expected or actual duration of surgery in hours
  - name: emergency_surgery
    type: boolean
    description: Whether the surgery is emergency/urgent
outputs:
  - name: ariscat_score
    type: integer
    description: Total ARISCAT score
  - name: risk_category
    type: string
    description: Risk category - Low (≤25), Intermediate (26-44), High (≥45)
---

# ARISCAT Score for Postoperative Pulmonary Complications

## Description
The ARISCAT (Assess Respiratory Risk in Surgical Patients in Catalonia) score predicts the risk of postoperative pulmonary complications (PPCs) including atelectasis, pneumonia, respiratory failure, and bronchospasm.

## Clinical Use Case
Used preoperatively to identify patients at elevated risk for pulmonary complications, enabling targeted preventive strategies such as lung expansion maneuvers, incentive spirometry, enhanced respiratory monitoring, and selective CPAP/BiPAP use.

## Calculation Steps

### Risk Factor Scoring

| Risk Factor | Category | Points |
|---|---|---|
| **Age (years)** | ≤59 | 0 |
| | 60-69 | 4 |
| | 70-79 | 8 |
| | ≥80 | 16 |
| **Preoperative SpO2 (%)** | ≥96 | 0 |
| | 91-95 | 8 |
| | ≤90 | 24 |
| **Respiratory infection in last month** | No | 0 |
| | Yes | 17 |
| **Preoperative anemia (Hb ≤10 g/dL)** | No | 0 |
| | Yes | 11 |
| **Surgical site** | Peripheral | 0 |
| | Upper abdominal | 15 |
| | Intrathoracic | 24 |
| **Duration of surgery (hours)** | ≤2 | 0 |
| | 2-3 | 16 |
| | >3 | 23 |
| **Emergency surgery** | No | 0 |
| | Yes | 8 |

### Risk Classification
- **Low risk**: Total ≤ 25 points
- **Intermediate risk**: Total 26-44 points
- **High risk**: Total ≥ 45 points

## Interpretation
- **Low risk (≤25)**: Standard perioperative care sufficient
- **Intermediate risk (26-44)**: Consider enhanced monitoring and lung expansion strategies
- **High risk (≥45)**: Implement aggressive pulmonary prevention: incentive spirometry, deep breathing exercises, early mobilization, selective CPAP, and heightened postoperative respiratory monitoring

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>


## References
- Canet J, et al. Prediction of postoperative pulmonary complications in a population-based surgical cohort. Anesthesiology. 2010;113(6):1338-1350.
- ARISCAT risk index validated in multicenter prospective cohort.