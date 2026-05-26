---
name: DECAF Score for Acute Exacerbation of COPD
description: Predicts in-hospital mortality in acute COPD exacerbation using dyspnea grade, eosinopenia, consolidation, acidemia, and atrial fibrillation.
inputs:
  - name: emrcd
    type: string
    description: "Extended MRC Dyspnea Scale grade. Options: '1-4' (not too dyspneic to leave house), '5a' (too dyspneic to leave house but independent with washing/dressing), '5b' (too dyspneic to leave house and wash/dress). If not documented, defaults to '1-4'."
  - name: eosinophils
    type: float
    description: "Absolute eosinophil count in x10^9/L. Eosinopenia defined as <0.05 x10^9/L."
  - name: consolidation
    type: boolean
    description: "Whether consolidation is present on chest X-ray."
  - name: ph
    type: float
    description: "Arterial blood pH. Acidemia defined as pH <7.30."
  - name: atrial_fibrillation
    type: boolean
    description: "Whether atrial fibrillation is present on EKG at presentation and/or history of paroxysmal atrial fibrillation."
outputs:
  - name: decaf_score
    type: integer
    description: "Total DECAF score (0-6), with higher scores indicating greater in-hospital mortality risk."
  - name: risk_category
    type: string
    description: "Risk category: Low (0-1), Intermediate (2), High (3-6)."
---

# DECAF Score for Acute Exacerbation of COPD

## Description
The DECAF Score is a validated tool for predicting in-hospital mortality in patients admitted with acute exacerbations of COPD. It uses five clinical variables readily available at the time of admission: dyspnea severity (extended MRC Dyspnea Scale), eosinopenia, consolidation on chest X-ray, acidemia, and atrial fibrillation.

## Clinical Use Case
Use in patients ≥35 years old, hospitalized with a primary diagnosis of acute exacerbation of COPD. Do not use in patients with comorbidity expected to limit survival <12 months, or in the outpatient setting or in patients whose COPD is stable.

## Calculation Steps
1. **eMRCD (Dyspnea Grade)**: Assess the patient's baseline dyspnea on a good day within the last 3 months:
   - eMRCD 1–4 (not too dyspneic to leave house): 0 points
   - eMRCD 5a (too dyspneic to leave house but independent with washing/dressing): +1 point
   - eMRCD 5b (too dyspneic to leave house and wash/dress): +2 points
2. **Eosinopenia**: Check absolute eosinophil count:
   - Eosinophils ≥0.05 × 10⁹/L: 0 points
   - Eosinophils <0.05 × 10⁹/L: +1 point
3. **Consolidation on Chest X-ray**:
   - No consolidation: 0 points
   - Consolidation present: +1 point
4. **Acidemia**: Check arterial blood pH:
   - pH ≥7.30: 0 points
   - pH <7.30: +1 point
5. **Atrial Fibrillation**: Assess EKG at presentation and/or history of paroxysmal AF:
   - No AF: 0 points
   - AF present: +1 point
6. **Total Score**: Sum all component points (range 0–6)

## Interpretation
| DECAF Score | Risk Category | In-Hospital Mortality | Management Recommendation |
|-------------|---------------|----------------------|--------------------------|
| 0–1         | Low           | Low (~1.5–2.4%)      | Routine management; may be candidate for early discharge |
| 2           | Intermediate  | Moderate (~5.2–5.5%) | Consider closer monitoring |
| 3–6         | High          | High (~11.1–24.0%)   | Consider early escalation, higher level of monitoring, or palliative care |

## References
- Steer J, Gibson GJ, Bourke SC. The DECAF Score: predicting hospital mortality in exacerbations of chronic obstructive pulmonary disease. Thorax. 2012;67(11):970-976.
- Echevarria C, Steer J, Heslop-Marshall K, et al. Validation of the DECAF score to predict hospital mortality in acute exacerbations of COPD. Thorax. 2016;71(2):133-140.

## How to Run

bash
python "DECAF Score for Acute Exacerbation of COPD/scripts/main.py" --patient_id <PATIENT_ID>


The script automatically:
1. Queries the EHR database for eosinophil count, pH, chest imaging, ECG, and diagnostic records
2. Infers eMRCD grade from clinical context (admission record, medical history)
3. Calculates and outputs the DECAF score with component details and risk category
