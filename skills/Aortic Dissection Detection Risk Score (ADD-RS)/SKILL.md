---
name: Aortic Dissection Detection Risk Score (ADD-RS)
description: Clinical decision tool to stratify risk of acute aortic dissection based on predisposing conditions, pain features, and examination findings.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: add_rs_score
    type: integer
    description: Total ADD-RS score (0-3)
  - name: risk_category
    type: string
    description: Risk stratification (Low/Intermediate/High)
---

# Aortic Dissection Detection Risk Score (ADD-RS)

## Description
The Aortic Dissection Detection Risk Score (ADD-RS) is a clinical decision tool developed from the International Registry of Acute Aortic Dissection (IRAD) to help clinicians systematically evaluate the likelihood of acute aortic dissection in patients presenting with compatible symptoms. It assigns points across three categories: predisposing conditions, pain features, and examination findings.

## Clinical Use Case
This score is used in the emergency department or acute care setting when a patient presents with chest, back, or abdominal pain and there is clinical concern for acute aortic syndrome. It helps determine the need for emergent imaging (CT angiography, TEE, MRI) to rule out aortic dissection before committing to other treatment pathways (e.g., antithrombotic therapy for ACS).

## Calculation Steps
The score evaluates three categories, each contributing a maximum of 1 point:

### Category 1 - Predisposing Conditions (max 1 point)
Score 1 if ANY of the following are present:
- Marfan syndrome or other connective tissue disease
- Family history of aortic disease
- Known aortic valve disease
- Known thoracic aortic aneurysm
- Recent aortic manipulation (including cardiac surgery, catheterization of the aorta)

### Category 2 - Pain Features (max 1 point)
Score 1 if ANY of the following pain characteristics are present:
- Chest, back, or abdominal pain that is:
  - Abrupt or sudden in onset
  - Severe in intensity
  - Tearing or ripping in quality

### Category 3 - Examination Features (max 1 point)
Score 1 if ANY of the following are present:
- Pulse deficit (absent or diminished pulse)
- Systolic blood pressure differential >20 mmHg between arms
- Focal neurological deficit
- Hypotension (SBP <90 mmHg), shock, or syncope

### Total Score
Sum of points from all three categories (range: 0-3).

## Interpretation
| Score | Risk Category | Action |
|-------|--------------|--------|
| 0 | Low | Aortic dissection unlikely; consider alternative diagnoses; clinical judgment for further workup |
| 1 | Intermediate | Cannot rule out dissection; consider D-dimer and/or imaging; close monitoring |
| 2-3 | High | High suspicion for aortic dissection; emergent imaging (CT angiography) required; avoid antithrombotics until dissection excluded |

## Important Considerations
- A score of 0 does not completely exclude aortic dissection; clinical judgment is essential
- In patients with intermediate or high scores, imaging should be performed BEFORE initiating antithrombotic therapy
- The score is most useful when there is diagnostic uncertainty between ACS and acute aortic syndrome
- Hypertension history, while a risk factor for aortic dissection, is not a standalone scoring criterion in ADD-RS but contributes to overall clinical suspicion

## References
- Rogers AM, Hermann LK, Booher AM, et al. Sensitivity of the aortic dissection detection risk score, a novel guideline-based tool for identification of acute aortic dissection at initial presentation: results from the International Registry of Acute Aortic Dissection. Circulation. 2011;123(20):2213-2218.
- Nazerian P, Morello F, Vanni S, et al. Integrated use of D-dimer and ADD-RS for the early diagnosis of acute aortic dissection. Eur Heart J. 2019;40(47):3842-3850.

## How to Run

python Aortic Dissection Detection Risk Score (ADD-RS)/scripts/main.py --patient_id <PATIENT_ID>
