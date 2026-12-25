---
name: HACOR Score
description: Predicts failure of noninvasive ventilation (NIV) in hypoxemic patients
inputs:
  - name: heart_rate
    type: integer
    description: Heart rate in beats per minute
  - name: ph
    type: float
    description: Arterial pH
  - name: gcs
    type: integer
    description: Glasgow Coma Scale score (15 if normal mental status)
  - name: pao2
    type: float
    description: Partial pressure of arterial oxygen in mm Hg
  - name: fio2
    type: float
    description: Fraction of inspired oxygen (as decimal, e.g. 0.80 for 80%)
  - name: respiratory_rate
    type: integer
    description: Respiratory rate in breaths per minute
outputs:
  - name: hacor_score
    type: integer
    description: HACOR score (0-25), with >5 indicating high risk of NIV failure
  - name: risk_category
    type: string
    description: Risk category (Low risk if score <=5, High risk if score >5)
---

# HACOR Score

## Description
The HACOR Score predicts failure of noninvasive ventilation (NIV) in hypoxemic patients. It should be applied 60 minutes after initiating NIV. The acronym stands for:

- **H**eart rate
- **A**cidosis (pH)
- **C**onsciousness (GCS)
- **O**xygenation (PaO₂/FiO₂)
- **R**espiratory rate

## Clinical Use Case
Use this score for hypoxemic patients who have been placed on noninvasive ventilation (e.g., BiPAP/CPAP) to assess whether NIV is likely to succeed or if early intubation should be considered. A score >5 at 1 hour of NIV corresponds to >80% risk of NIV failure.

## Calculation Steps

### Heart rate (beats/min)
- ≤120: 0 points
- ≥121: 1 point

### Acidosis (pH)
- ≥7.35: 0 points
- 7.30–7.34: 2 points
- 7.25–7.29: 3 points
- <7.25: 4 points

### Consciousness (GCS)
- 15: 0 points
- 13–14: 2 points
- 11–12: 5 points
- ≤10: 10 points

### Oxygenation (PaO₂/FiO₂), mm Hg
- ≥201: 0 points
- 176–200: 2 points
- 151–175: 3 points
- 126–150: 4 points
- 101–125: 5 points
- ≤100: 6 points

### Respiratory rate (breaths/min)
- ≤30: 0 points
- 31–35: 1 point
- 36–40: 2 points
- 41–45: 3 points
- ≥46: 4 points

## Interpretation
- **Score ≤5**: Low risk of NIV failure. Continue NIV with close monitoring.
- **Score >5**: High risk of NIV failure (>80% risk). Consider early intubation to reduce in-hospital mortality.

## References
- Duan J, et al. Early assessment of the efficacy of noninvasive ventilation: a simple score. Crit Care. 2017;21(1):54.
- Duan J, et al. An updated HACOR score for predicting the failure of noninvasive ventilation. Crit Care. 2022;26:153.

## How to Run

To calculate the HACOR Score for a specific patient, run the following command:

bash
python HACOR\ Score/scripts/main.py --patient_id <PATIENT_ID>


The script will:
1. Query the EHR database for the patient's vital signs (heart rate, respiratory rate) and laboratory results (pH, PaO2, FiO2)
2. Use GCS = 15 as default if not explicitly documented; infer from clinical text (e.g., 'confused, follows commands' → GCS 13)
3. Calculate the PaO2/FiO2 ratio
4. Compute the HACOR score and risk category
5. Output the results