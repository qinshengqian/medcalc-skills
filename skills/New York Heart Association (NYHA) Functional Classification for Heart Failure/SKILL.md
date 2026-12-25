---
name: New York Heart Association (NYHA) Functional Classification for Heart Failure
description: Classifies the severity of heart failure based on the degree of functional limitation caused by symptoms during physical activity.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to retrieve clinical data from the EHR.
outputs:
  - name: nyha_class
    type: string
    description: The NYHA functional class (I, II, III, or IV) assigned based on symptom severity.
  - name: nyha_description
    type: string
    description: A detailed description of the assigned NYHA class criteria.
---

# New York Heart Association (NYHA) Functional Classification for Heart Failure

## Description
The NYHA Functional Classification is a simple, widely used system that categorizes patients with heart failure based on their degree of functional limitation due to cardiac symptoms. It is assessed based on the patient's reported symptoms during physical activity and at rest.

## Clinical Use Case
This classification is used to:
- Assess functional status in patients with heart failure and valvular heart disease
- Guide treatment decisions and prognosis estimation
- Track disease progression over time
- Determine eligibility for certain interventions (e.g., transcatheter aortic valve replacement)

## NYHA Classes

| Class | Description |
|-------|-------------|
| I | No limitation of physical activity. Ordinary physical activity does not cause undue fatigue, palpitation, or dyspnea. |
| II | Slight limitation of physical activity. Comfortable at rest, but ordinary physical activity results in fatigue, palpitation, or dyspnea. |
| III | Marked limitation of physical activity. Comfortable at rest, but less than ordinary physical activity causes fatigue, palpitation, or dyspnea. |
| IV | Unable to carry on any physical activity without discomfort. Symptoms of heart failure at rest. If any physical activity is undertaken, discomfort is increased. |

## Calculation Steps
1. Retrieve the patient's admission record, including chief complaints, present illness, and diagnoses from the EHR.
2. Analyze the symptom descriptions to determine:
   - Whether the patient is comfortable at rest
   - The level of activity that provokes symptoms (ordinary vs. less than ordinary vs. at rest)
3. Also review diagnostic records and examination reports for supporting evidence (e.g., echo findings, elevated BNP).
4. Assign the appropriate NYHA class based on the symptom pattern:
   - No symptoms with any activity → Class I
   - Symptoms with ordinary activity only → Class II
   - Symptoms with less than ordinary activity, comfortable at rest → Class III
   - Symptoms at rest → Class IV
5. If NYHA class is explicitly documented in the medical record, use that as confirmation.

## Interpretation
- **Class I**: Mild heart failure — no functional impairment
- **Class II**: Mild-moderate heart failure — slight functional impairment
- **Class III**: Moderate-severe heart failure — marked functional impairment
- **Class IV**: Severe heart failure — symptoms at rest, highest morbidity/mortality risk

## References
1. The Criteria Committee of the New York Heart Association. Nomenclature and Criteria for Diagnosis of Diseases of the Heart and Great Vessels. 9th ed. Boston, Mass: Little, Brown & Co; 1994.
2. American College of Cardiology/American Heart Association. Guidelines for the Diagnosis and Management of Heart Failure in Adults.

## How to Run
bash
python "New York Heart Association (NYHA) Functional Classification for Heart Failure/scripts/main.py" --patient_id <PATIENT_ID>
