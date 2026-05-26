---
name: VISION perioperative risk using NT-proBNP
description: Predicts 30-day risk of myocardial infarction, vascular death, and all-cause death in patients having non-cardiac surgery using preoperative NT-proBNP and Revised Cardiac Risk Index predictors.
inputs:
  - name: high_risk_surgery
    type: boolean
    description: Intraperitoneal, intrathoracic, or suprainguinal vascular surgery
  - name: history_ischemic_heart_disease
    type: boolean
    description: History of ischemic heart disease (MI, positive stress test, angina, nitrate use, or prior revascularization)
  - name: history_congestive_heart_failure
    type: boolean
    description: History of congestive heart failure
  - name: history_cerebrovascular_disease
    type: boolean
    description: History of cerebrovascular disease (stroke or TIA)
  - name: diabetes_insulin_treated
    type: boolean
    description: Diabetes treated with insulin before surgery
  - name: creatinine_gt_2_mg_dL
    type: boolean
    description: Preoperative serum creatinine >177 µmol/L (>2 mg/dL)
  - name: nt_probnp
    type: float
    description: Preoperative NT-proBNP level in ng/L
outputs:
  - name: mi_risk
    type: float
    description: 30-day risk of myocardial infarction (%)
  - name: vascular_death_risk
    type: float
    description: 30-day risk of vascular death (%)
  - name: all_cause_death_risk
    type: float
    description: 30-day risk of all-cause mortality (%)
---

# VISION Perioperative Risk Using NT-proBNP

## Description
Developed in a cohort of 10,402 patients age 45 and older who had major noncardiac surgery from the VISION study, this tool uses preoperative NT-proBNP in addition to other predictors from the Revised Cardiac Risk Index to provide updated estimates of perioperative cardiovascular risk up to 30 days after surgery.

## Clinical Use Case
This calculator is used for preoperative cardiac risk assessment in patients aged 45 years or older undergoing major noncardiac surgery. It is particularly useful when NT-proBNP is available and can refine risk estimates beyond the traditional Revised Cardiac Risk Index (RCRI) alone. The 2024 AHA/ACC guidelines and CCS guidelines recommend measuring NT-proBNP or BNP before noncardiac surgery to enhance perioperative cardiac risk estimation, especially in patients 65 years or older, those with RCRI ≥1, or those undergoing major surgery.

## Calculation Steps
1. Determine if the surgery is high-risk (intraperitoneal, intrathoracic, or suprainguinal vascular).
2. Assess Revised Cardiac Risk Index predictors: ischemic heart disease, congestive heart failure, cerebrovascular disease, insulin-treated diabetes, and creatinine >2 mg/dL.
3. Categorize NT-proBNP level:
   - <100 ng/L
   - 100–299 ng/L
   - 300–899 ng/L
   - 900–1799 ng/L
   - ≥1800 ng/L
4. Apply the VISION model to estimate 30-day risk of MI, vascular death, and all-cause mortality.

## Risk Categories (30-day)
| NT-proBNP (ng/L) | MI Risk (%) | Vascular Death (%) | All-Cause Death (%) |
|------------------|-------------|--------------------|---------------------|
| <100             | ~0.3        | ~0.2               | ~0.3                |
| 100–299          | ~0.8        | ~0.5               | ~0.7                |
| 300–899          | ~3.0        | ~1.8               | ~2.5                |
| 900–1799         | ~6.5        | ~4.0               | ~6.0                |
| ≥1800            | ~12.0       | ~8.0               | ~10.0               |

Note: These are approximate risk estimates that incorporate RCRI predictors. Actual risk varies based on the number of RCRI factors present.

## Interpretation
- NT-proBNP ≥300 ng/L identifies patients at elevated perioperative cardiac risk who warrant enhanced postoperative surveillance.
- Per CCS guidelines, patients with NT-proBNP ≥300 ng/L (or BNP ≥92 ng/L) should have postoperative ECG in the PACU and daily troponin measurements for 48–72 hours.
- An elevated NT-proBNP in the context of limited functional capacity further elevates concern and supports more aggressive monitoring.

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>


## References
- Duceppe E, Patel A, Chan MTV, et al. Preoperative N-Terminal Pro-B-Type Natriuretic Peptide and Cardiovascular Events After Noncardiac Surgery: A Cohort Study. Ann Intern Med. 2019;170(7):455-465.
- Duceppe E, Parlow J, MacDonald P, et al. Canadian Cardiovascular Society Guidelines on Perioperative Cardiac Risk Assessment and Management for Patients Who Undergo Noncardiac Surgery. Can J Cardiol. 2017;33(1):17-32.
- Thompson A, et al. 2024 AHA/ACC/ACS/ASNC/HRS/SCA/SCCT/SCMR/SVM Guideline for Perioperative Management. Circulation. 2024.