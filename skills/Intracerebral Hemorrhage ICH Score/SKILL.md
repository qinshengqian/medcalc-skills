---
name: Intracerebral Hemorrhage (ICH) Score
description: Calculates the ICH Score to estimate 30-day mortality risk in patients with intracerebral hemorrhage based on GCS, ICH volume, intraventricular hemorrhage, infratentorial origin, and age.
inputs:
  - name: gcs_score
    type: integer
    description: Glasgow Coma Scale score (3-15)
  - name: ich_volume_ml
    type: float
    description: Intracerebral hemorrhage volume in milliliters (measured by ABC/2 method on CT)
  - name: intraventricular_hemorrhage
    type: boolean
    description: Whether intraventricular hemorrhage is present on CT
  - name: infratentorial_origin
    type: boolean
    description: Whether the ICH originates in the infratentorial compartment (brainstem or cerebellum)
  - name: age_years
    type: integer
    description: Patient age in years
outputs:
  - name: ich_score
    type: integer
    description: Total ICH Score (0-6)
  - name: mortality_estimate
    type: string
    description: Estimated 30-day mortality based on the score
---

# Intracerebral Hemorrhage (ICH) Score

## Description
The ICH Score is a validated clinical grading scale used to estimate 30-day mortality in patients with spontaneous intracerebral hemorrhage. It combines clinical and radiographic findings into a simple 0–6 point scale.

## Clinical Use Case
- Used in the emergency department or ICU for patients with spontaneous intracerebral hemorrhage
- Helps stratify patients by mortality risk
- Guides goals-of-care discussions with families
- Facilitates communication between clinical teams

## Calculation Steps
The ICH Score is the sum of the following components:

| Component | Criteria | Points |
|---|---|---|
| GCS Score | 3–4 | 2 |
| | 5–12 | 1 |
| | 13–15 | 0 |
| ICH Volume | ≥30 mL | 1 |
| | <30 mL | 0 |
| Intraventricular Hemorrhage (IVH) | Yes | 1 |
| | No | 0 |
| Infratentorial Origin | Yes | 1 |
| | No | 0 |
| Age | ≥80 years | 1 |
| | <80 years | 0 |

**Total Score = Sum of all component points (range 0–6)**

## Interpretation

| ICH Score | 30-Day Mortality Rate (approximate) |
|---|---|
| 0 | ~0% |
| 1 | ~13% |
| 2 | ~26% |
| 3 | ~56% |
| 4 | ~71% |
| 5 | ~100% |
| 6 | ~100% (rarely observed) |

### Important Clinical Note
The ICH Score is **only applicable to patients with confirmed intracerebral hemorrhage**. If CT shows no hemorrhage (i.e., ischemic stroke), the score is not clinically applicable, though individual components (GCS, age) remain relevant for other scoring systems.

## References
- Hemphill JC, Bonovich DC, Besmertis L, Manley GT, Johnston SC. The ICH Score: A Simple, Reliable Grading Scale for Intracerebral Hemorrhage. *Stroke*. 2001;32:891-897.
- Hemphill JC, Farrant M, Neill TA. Prospective Validation of the ICH Score for 12-Month Functional Outcome. *Neurology*. 2009;73:1088-1094.

## How to Run
bash
python "Intracerebral Hemorrhage ICH Score/scripts/main.py" --patient_id <PATIENT_ID>


The script will:
1. Query the EHR database for the patient's age, CT head findings (ICH volume, IVH, infratentorial origin), and GCS
2. Calculate the ICH Score components
3. Output the total score and estimated 30-day mortality