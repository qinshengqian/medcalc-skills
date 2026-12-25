---
name: MADIT-ICD Benefit Score
description: Predicts the likelihood of ICD benefit for primary prevention in patients with reduced LVEF (≤35%), balancing VT/VF risk against non-arrhythmic mortality risk.
inputs:
  - name: lvef
    type: integer
    description: Left ventricular ejection fraction (%). Score is applicable for LVEF ≤35% per primary prevention ICD guidelines. LVEF ≤25% earns 1 scoring point.
  - name: atrial_arrhythmia
    type: boolean
    description: Presence of atrial arrhythmia (e.g., atrial fibrillation, atrial flutter)
  - name: age
    type: integer
    description: Patient age in years
  - name: heart_rate
    type: integer
    description: Heart rate in bpm
  - name: sbp
    type: integer
    description: Systolic blood pressure in mmHg
  - name: mi_history
    type: boolean
    description: History of prior myocardial infarction
  - name: male
    type: boolean
    description: Male sex
  - name: nsvt
    type: boolean
    description: Prior non-sustained ventricular tachycardia
  - name: crtd
    type: boolean
    description: Cardiac resynchronization therapy-defibrillator (CRT-D) device
  - name: nyha
    type: integer
    description: NYHA functional class (I-IV)
  - name: diabetes
    type: boolean
    description: History of diabetes mellitus
  - name: bmi
    type: float
    description: Body mass index in kg/m²
outputs:
  - name: madit_icd_score
    type: integer
    description: Total MADIT-ICD Benefit Score (0-12 points), or 'Not applicable' if LVEF > 35%
  - name: interpretation
    type: string
    description: Clinical interpretation of the score
---

# MADIT-ICD Benefit Score

## Description
The MADIT-ICD Benefit Score predicts the likelihood of benefit from a primary prevention implantable cardioverter-defibrillator (ICD) in patients with reduced left ventricular ejection fraction (LVEF ≤35%). It integrates the competing risks of ventricular tachyarrhythmia (VT/VF) against non-arrhythmic mortality.

## Clinical Use Case
This score is used for shared decision-making in ICD candidates with a low LVEF (≤35%). Current guidelines provide a Class I recommendation for primary ICD implantation in patients with LVEF ≤35%, but the benefit is not uniform. The score helps identify patients who are most likely to benefit from ICD therapy versus those at high risk of non-arrhythmic death who may not benefit.

**Important**: This score is NOT applicable to patients with preserved ejection fraction (HFpEF, LVEF >35%). If LVEF >35%, the score returns "Not applicable."

## Calculation Steps
1. Verify LVEF ≤35% (if >35%, score is not applicable)
2. Assign 1 point for each of the following criteria that are met:
   - LVEF ≤25%
   - Atrial arrhythmia present
   - Age <75 years
   - Heart rate >75 bpm
   - SBP <140 mmHg
   - Prior myocardial infarction
   - Male sex
   - Prior non-sustained VT (NSVT)
   - CRT-D device
   - NYHA class ≥II
   - Diabetes mellitus
   - BMI <23 kg/m²
3. Sum points (range 0-12)

## Interpretation
- **Higher scores**: Greater predicted ICD benefit (higher VT/VF risk relative to non-arrhythmic death risk)
- **Lower scores**: Less predicted ICD benefit (non-arrhythmic mortality risk may outweigh arrhythmic risk)
- Score categories are typically divided into low, intermediate, and high benefit groups

## References
Younis A, Goldberger JJ, Kutyifa V, et al. Predicted benefit of an implantable cardioverter-defibrillator: the MADIT-ICD benefit score. Eur Heart J. 2021;42(17):1676-1684. doi: 10.1093/eurheartj/ehaa1057. PMID: 33417692

## How to Run

python scripts/main.py --patient_id <PATIENT_ID>
