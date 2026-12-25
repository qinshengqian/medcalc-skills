---
name: Caprini Score for Venous Thromboembolism (2005)
description: Stratifies VTE risk in surgical patients, guiding prophylaxis decisions based on patient-specific risk factors.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: caprini_score
    type: integer
    description: The total Caprini Score (2005) summing all applicable risk factor points
  - name: risk_category
    type: string
    description: Risk category based on score (Low=0, Moderate=1-2, High=3-4, Highest>=5)
  - name: score_breakdown
    type: string
    description: Detailed breakdown of each contributing risk factor and its point value
---

# Caprini Score for Venous Thromboembolism (2005)

## Description
The Caprini Score (2005) is a validated risk assessment model that stratifies venous thromboembolism (VTE) risk in surgical patients. It assigns points based on patient-specific clinical factors including age, type of surgery, comorbidities, history of VTE or thrombophilia, and mobility status. The total score guides prophylaxis decisions.

## Clinical Use Case
Used for preoperative and perioperative VTE risk assessment in surgical patients to determine appropriate thromboprophylaxis intensity (mechanical vs. pharmacologic, drug selection, duration).

## Calculation Steps
1. **Query patient data** from EHR tables: patient_information (age, gender), vital_signs (height, weight → BMI), diagnostic_record (comorbidities, fracture, VTE history, malignancy), admission_record (past medical history, mobility, surgery details), order_inpatient (medications, procedures).
2. **Assign points** for each Caprini risk factor present:
   - **Age**: ≤40=0, 41-60=+1, 61-74=+2, ≥75=+3
   - **Surgery type**: None=0, Minor=+1, Major (>45min)=+2, Elective major lower extremity arthroplasty=+5
   - **Recent events (<1 month)**: Major surgery=+1, CHF=+1, Sepsis=+1, Pneumonia=+1
   - **Immobilization**: Bed rest (medical patient)=+1, Confined to bed >72h=+2, Immobilizing plaster cast=+2
   - **Trauma/Surgical factors**: Hip/pelvis/leg fracture=+5, Stroke=+5, Multiple trauma=+5, Acute spinal cord injury=+5
   - **Venous disease/clotting disorder**: Varicose veins=+1, Current swollen legs=+1, Current central venous access=+2, History of DVT/PE=+3, Family history of thrombosis=+3, Factor V Leiden=+3, Prothrombin 20210A=+3, Elevated homocysteine=+3, Lupus anticoagulant=+3, Anticardiolipin antibody=+3, HIT=+3, Other thrombophilia=+3
   - **Other history**: IBD=+1, BMI >25=+1, Acute MI=+1, COPD=+1, Present/previous malignancy=+2, Other risk factors=+1
3. **Sum all points** to get total Caprini Score.
4. **Classify risk**: Low (0), Moderate (1-2), High (3-4), Highest (≥5).

## Interpretation
- **Score 0 (Low Risk)**: Early ambulation; no specific pharmacologic prophylaxis required
- **Score 1-2 (Moderate Risk)**: Mechanical prophylaxis (SCDs) or pharmacologic prophylaxis
- **Score 3-4 (High Risk)**: Pharmacologic prophylaxis (e.g., LMWH, UFH, fondaparinux) ± mechanical prophylaxis
- **Score ≥5 (Highest Risk)**: Aggressive pharmacologic prophylaxis + mechanical prophylaxis; consider extended prophylaxis post-discharge (up to 30 days)

## References
- Caprini JA. Thrombosis risk assessment as a guide for quality care. Int Angiol. 2005;24(1):47-52.
- MDCalc: https://www.mdcalc.com/calc/3970/caprini-score-venous-thromboembolism-2005

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>

Example:
bash
python scripts/main.py --patient_id P000416_a3fe9173
