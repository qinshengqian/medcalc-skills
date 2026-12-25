---
name: HEART Pathway for Early Discharge in Acute Chest Pain
description: Identifies emergency department patients with acute chest pain for early discharge based on History, ECG, Age, Risk factors, and Troponin.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: heart_score
    type: integer
    description: Total HEART score (0-10)
  - name: risk_category
    type: string
    description: Risk category (Low, Intermediate, High)
  - name: recommendation
    type: string
    description: Clinical recommendation based on the score
---

# HEART Pathway for Early Discharge in Acute Chest Pain

## Description
The HEART Pathway is an accelerated diagnostic protocol (ADP) that combines the HEART Score with serial troponin testing to identify emergency department patients with acute chest pain who are safe for early discharge. It uses five components: History, ECG, Age, Risk factors, and initial Troponin to stratify patients into risk categories.

## Clinical Use Case
Use in patients ≥21 years old presenting with symptoms suggestive of ACS. Do not use if:
- New ST-segment elevation ≥1 mm or other new EKG changes indicating STEMI
- Hypotension
- Life expectancy less than 1 year
- Noncardiac medical/surgical/psychiatric illness requiring admission

## Calculation Steps

### 1. History (0-2 points)
- Slightly suspicious: 0 points
- Moderately suspicious: 1 point
- Highly suspicious: 2 points

### 2. ECG (0-2 points)
- Normal: 0 points
- Non-specific repolarization disturbance (including LBBB, LVH, digoxin effect): 1 point
- Significant ST depression (not due to LBBB, LVH, or digoxin): 2 points

### 3. Age (0-2 points)
- <45: 0 points
- 45-64: 1 point
- ≥65: 2 points

### 4. Risk Factors (0-2 points)
Risk factors include: HTN, hypercholesterolemia, DM, obesity (BMI >30), smoking (current or ≤3 mo cessation), positive family history (parent/sibling with CVD before age 65). Atherosclerotic disease: prior MI, PCI/CABG, CVA/TIA, or peripheral arterial disease.
- No known risk factors: 0 points
- 1-2 risk factors: 1 point
- ≥3 risk factors or history of atherosclerotic disease: 2 points

### 5. Initial Troponin (0-2 points)
Use local assays and corresponding cutoffs.
- ≤normal limit: 0 points
- 1-3x normal limit: 1 point
- >3x normal limit: 2 points

### Total Score and Interpretation
- 0-3 points: Low risk (0.9-1.7% 30-day MACE) — Repeat troponin at 3 hours; if negative, discharge home with outpatient follow-up
- 4-10 points: Intermediate/High risk — Requires admission, serial cardiac biomarkers and EKG, and cardiology consult

## Interpretation
The HEART Pathway is designed to identify low-risk patients safe for early discharge. A score ≤3 with a negative follow-up troponin at 3 hours supports safe discharge. Scores >3 warrant admission and full cardiac workup. Clinician judgment should always prevail over the score.

## How to Run
bash
python "HEART Pathway for Early Discharge in Acute Chest Pain/scripts/main.py" --patient_id <PATIENT_ID> [--age <AGE>]

Note: If the patient's birth_date is not available in the database, use the --age flag to provide the patient's age directly.


## References
- Mahler SA, Riley RF, Hiestand BC, et al. The HEART Pathway randomized trial: identifying emergency department patients with acute chest pain for early discharge. Circ Cardiovasc Qual Outcomes. 2015;8(2):195-203.
- Mahler SA, Lenoir KM, Wells BJ, et al. Safely Identifying Emergency Department Patients With Acute Chest Pain for Early Discharge. Circulation. 2018;138(22):2457-2468.
- MDCalc: HEART Pathway for Early Discharge in Acute Chest Pain. https://www.mdcalc.com/calc/3975/heart-pathway-early-discharge-acute-chest-pain