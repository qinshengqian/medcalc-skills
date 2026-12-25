---
name: Shock Index
description: Bedside assessment of hemodynamic status by calculating the ratio of heart rate to systolic blood pressure, useful for detecting occult hypovolemic or cardiogenic shock.
inputs:
  - name: heart_rate
    type: float
    description: Patient heart rate in beats per minute
  - name: systolic_pressure
    type: float
    description: Patient systolic blood pressure in mmHg
outputs:
  - name: shock_index
    type: float
    description: Ratio of heart rate to systolic blood pressure
---

# Shock Index

## Description
The Shock Index (SI) is a simple, rapid bedside calculation defined as heart rate divided by systolic blood pressure (HR/SBP). It was first described by Allgöwer and Burri in 1967 as a clinical indicator of acute blood loss. A normal Shock Index is 0.5–0.7. An elevated Shock Index suggests hemodynamic compromise even when vital signs may individually appear within acceptable ranges.

## Clinical Use Case
- **Early detection of occult shock**: Patients with significant blood loss, sepsis, or cardiogenic shock may maintain a "normal" blood pressure through compensatory tachycardia. The Shock Index captures this compensation.
- **Risk stratification in STEMI/NSTEMI**: An elevated Shock Index on presentation is associated with increased in-hospital mortality in acute coronary syndromes.
- **Trauma triage**: SI > 0.9–1.0 identifies patients at risk for significant hemorrhage requiring intervention.
- **Sepsis and ED triage**: Elevated SI correlates with ICU admission and mortality.

## Calculation Steps
1. Obtain the patient's heart rate (HR) in beats per minute
2. Obtain the patient's systolic blood pressure (SBP) in mmHg
3. Calculate: **Shock Index = HR / SBP**

## Interpretation
| Shock Index Range | Interpretation |
|-------------------|----------------|
| 0.5 – 0.7         | Normal |
| 0.8 – 0.9         | Mildly elevated; early compensatory response; consider occult hypoperfusion |
| 1.0 – 1.4         | Significantly elevated; likely hemodynamic compromise; high risk |
| ≥ 1.5             | Severe; indicates overt shock; associated with high mortality |

- **SI ≥ 0.7** is considered abnormal in most clinical contexts
- **SI ≥ 1.0** is a widely used threshold indicating significant hemodynamic instability

## References
1. Allgöwer M, Burri C. Schockindex. Dtsch Med Wochenschr. 1967;92(43):1947-1950.
2. Birkhahn RH, et al. Shock index in the emergency department: a useful predictor of mortality? Am J Emerg Med. 2005.
3. Rady MY, et al. Shock index: a re-evaluation in acute circulatory failure. Resuscitation. 1992.
4. Mutschler M, et al. The Shock Index revisited – A fast guide to transfusion requirement? J Trauma Acute Care Surg. 2013.

## How to Run
bash
python "Shock Index/scripts/main.py" --patient_id <PATIENT_ID>
