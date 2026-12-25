---
name: Licurse Score for Renal Ultrasound
description: Predicts probability of hydronephrosis on renal ultrasonography (RUS) requiring urologic intervention in adult patients with acute kidney injury using 7 clinical variables.
inputs:
  - name: history_of_hydronephrosis
    type: boolean
    description: Documented history of hydronephrosis in the medical record or any imaging history of HN in the 2 years prior to the current RUS
  - name: nonblack_race
    type: boolean
    description: Patient is of nonblack race
  - name: recurrent_uti
    type: boolean
    description: History of recurrent urinary tract infections
  - name: diagnosis_consistent_with_obstruction
    type: boolean
    description: Diagnosis consistent with possible obstruction (BPH, abdominal/pelvic cancer, neurogenic bladder, single functional kidney, or previous pelvic surgery)
  - name: absence_of_nephrotoxic_medications
    type: boolean
    description: No exposure to inpatient nephrotoxic medications (aspirin >81 mg/d, diuretics, ACE inhibitors, IV vancomycin)
  - name: absence_of_chf
    type: boolean
    description: No history of congestive heart failure
  - name: absence_of_prerenal_aki
    type: boolean
    description: No prerenal AKI (no use of pressors, no sepsis)
outputs:
  - name: licurse_score
    type: integer
    description: Total Licurse Score (0-10)
  - name: risk_category
    type: string
    description: Risk category (Low/Medium/High)
  - name: probability_hn
    type: string
    description: Estimated probability range of hydronephrosis
  - name: recommendation
    type: string
    description: Clinical recommendation based on risk category
---

# Licurse Score for Renal Ultrasound

## Description
The Licurse Score for Renal Ultrasound predicts the probability of hydronephrosis on renal ultrasonography (RUS) requiring urologic intervention in adult patients with acute kidney injury. The original model uses 7 clinical variables to stratify patients into low, medium, and high risk categories for obstructive uropathy.

## Clinical Use Case
This score is used when evaluating adult inpatients with acute kidney injury to determine whether renal ultrasonography is likely to find hydronephrosis requiring urologic intervention. It helps avoid unnecessary imaging in patients at low risk for obstructive uropathy.

## Calculation Steps
1. Assess each of the 7 clinical variables and assign points:
   - **History of hydronephrosis**: Yes = 4 points, No = 0 points (automatic high risk if present)
   - **Nonblack race**: Yes = 1 point, No = 0 points
   - **Recurrent urinary tract infections**: Yes = 1 point, No = 0 points
   - **Diagnosis consistent with possible obstruction** (BPH, abdominal/pelvic cancer, neurogenic bladder, single functional kidney, or previous pelvic surgery): Yes = 1 point, No = 0 points
   - **Absence of nephrotoxic medications** (no exposure to aspirin >81 mg/d, diuretics, ACE inhibitors, or IV vancomycin): Yes = 1 point, No = 0 points
   - **Absence of CHF**: Yes = 1 point, No = 0 points
   - **Absence of prerenal AKI** (no pressors, no sepsis): Yes = 1 point, No = 0 points
2. Sum the points to obtain the total Licurse Score (range 0-10).
3. Stratify risk based on the total score.

## Interpretation
- **Low risk (score ≤2 pts):** ~1-20% probability of HN. Consider deferring renal ultrasound. Focus evaluation and management on prerenal and intrinsic causes. Reassess if the clinical picture changes or AKI persists despite appropriate treatment for prerenal/intrinsic etiologies. NPV ~96-97% for HN, ~99% for HN requiring intervention.
- **Medium risk (score 3 pts):** ~20-40% probability of HN. Weigh the need for imaging against other clinical clues. Consider nephrology consultation.
- **High risk (score >3 pts):** >40% probability of HN. Obtain a renal ultrasound. Consult urology if obstruction is suspected or confirmed. If confirmed, proceed to decompression (e.g., catheter, nephrostomy, stent) and address reversible contributors.

**Important Caveats:**
- Patients with known renal abnormalities (horseshoe kidney, solitary kidney, renal transplant) are high-risk and should undergo renal ultrasound irrespective of score, as delayed recognition of obstruction can have serious consequences.
- History of hydronephrosis alone (4 points) automatically places the patient in the high-risk category.
- Interpret the score alongside clinical findings; if obstruction is strongly suspected or the patient is otherwise high-risk, obtain imaging regardless of score.

## References
- Licurse A, Kim MC, Dziura JD, et al. Renal ultrasonography in the evaluation of acute kidney injury: development of a risk stratification framework. Arch Intern Med. 2010;170(21):1900-1907.
- Ip IK, Silveira PC, Alper EC, et al. External validation of risk stratification strategy in the use of renal ultrasonography in the evaluation of acute kidney injury. J Hosp Med. 2016;11(11):763-767.
- MDCalc: Licurse Score for Renal Ultrasound. https://www.mdcalc.com/calc/10063/licurse-score-renal-ultrasound

## How to Run
bash
python "Licurse Score for Renal Ultrasound/scripts/main.py" --patient_id <PATIENT_ID>
