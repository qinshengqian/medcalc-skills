---
name: RADS (Radiologist's Score) for Smoke Inhalation Injury
description: Stratifies severity of inhalation injury on chest CT by scoring the worst finding in each of 8 lung quadrants.
inputs:
  - name: left_q1
    type: integer
    description: Worst finding in 1st quadrant left lung (0=Normal, 1=Interstitial markings, 2=GGO, 3=Consolidation)
  - name: left_q2
    type: integer
    description: Worst finding in 2nd quadrant left lung (0=Normal, 1=Interstitial markings, 2=GGO, 3=Consolidation)
  - name: left_q3
    type: integer
    description: Worst finding in 3rd quadrant left lung (0=Normal, 1=Interstitial markings, 2=GGO, 3=Consolidation)
  - name: left_q4
    type: integer
    description: Worst finding in 4th quadrant left lung (0=Normal, 1=Interstitial markings, 2=GGO, 3=Consolidation)
  - name: right_q1
    type: integer
    description: Worst finding in 1st quadrant right lung (0=Normal, 1=Interstitial markings, 2=GGO, 3=Consolidation)
  - name: right_q2
    type: integer
    description: Worst finding in 2nd quadrant right lung (0=Normal, 1=Interstitial markings, 2=GGO, 3=Consolidation)
  - name: right_q3
    type: integer
    description: Worst finding in 3rd quadrant right lung (0=Normal, 1=Interstitial markings, 2=GGO, 3=Consolidation)
  - name: right_q4
    type: integer
    description: Worst finding in 4th quadrant right lung (0=Normal, 1=Interstitial markings, 2=GGO, 3=Consolidation)
outputs:
  - name: rads_score
    type: integer
    description: Total RADS score (sum of all 8 quadrants) for a single CT slice
  - name: risk_level
    type: string
    description: Risk stratification based on RADS score (<=8 lower risk, >8 higher risk)
---

# RADS (Radiologist's Score) for Smoke Inhalation Injury

## Description
The RADS (Radiologist's Score) for Smoke Inhalation Injury stratifies the severity of inhalation injury detected on chest computed tomography (CT). It evaluates the worst finding in each of 8 lung quadrants (4 per lung) on a single CT slice, assigning points based on the most severe abnormality present.

## Clinical Use Case
Used in patients with suspected or confirmed smoke inhalation injury who have undergone chest CT imaging. Helps quantify the extent of parenchymal lung involvement to guide decisions about level of care (ICU vs. step-down vs. floor) and respiratory support strategy.

## Calculation Steps
1. Identify a representative CT slice through the lung parenchyma.
2. Divide the slice into 4 quadrants per lung (8 total).
3. For each quadrant, assign a score based on the worst finding:
   - Normal = 0
   - Increased interstitial markings = 1
   - Ground glass opacification (GGO) = 2
   - Consolidation = 3
4. Sum the scores across all 8 quadrants to get the RADS for that slice.
5. For full scan scoring, calculate RADS for each slice and average across all slices.

## Interpretation
- **RADS ≤ 8**: Lower risk of composite endpoint (pneumonia, ALI/ARDS, death)
- **RADS > 8**: Higher risk of adverse outcomes; associated with significantly increased risk of pneumonia, acute lung injury/ARDS, and mortality

A high RADS score (>8 per slice) combined with positive bronchoscopy findings is associated with a 12.7-fold increase in adverse outcomes.

## How to Run
bash
python "RADS (Radiologist's Score) for Smoke Inhalation Injury/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Patel PH. Calculated Decisions: RADS (Radiologist's Score) for Smoke Inhalation Injury. Emerg Med Pract. 2018;20(3 Suppl):S3-S4.
- Oh JS et al. Radiologist's Score for Smoke Inhalation Injury.
- Walker PF et al. Diagnosis and management of inhalation injury. J Burn Care Res. 2015;36(2):e200-e209.