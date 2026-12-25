---
name: ISTH Criteria for Disseminated Intravascular Coagulation (DIC)
description: Calculates the ISTH DIC score to diagnose overt disseminated intravascular coagulation based on platelet count, fibrin-related markers (D-dimer), prothrombin time prolongation, and fibrinogen level.
inputs:
  - name: platelet_count
    type: float
    description: Platelet count in x10^9/L
  - name: d_dimer
    type: float
    description: D-dimer value in mg/L FEU
  - name: d_dimer_uln
    type: float
    description: Upper limit of normal for D-dimer in mg/L FEU
  - name: pt_seconds
    type: float
    description: Prothrombin time in seconds
  - name: pt_normal_high
    type: float
    description: Upper limit of normal for PT in seconds
  - name: fibrinogen
    type: float
    description: Fibrinogen level in mg/dL
outputs:
  - name: platelet_score
    type: integer
    description: Score for platelet count (0, 1, or 2)
  - name: fibrin_marker_score
    type: integer
    description: Score for fibrin-related markers (0, 2, or 3)
  - name: pt_score
    type: integer
    description: Score for PT prolongation (0, 1, or 2)
  - name: fibrinogen_score
    type: integer
    description: Score for fibrinogen level (0 or 1)
  - name: total_score
    type: integer
    description: Total ISTH DIC score (0-8)
  - name: interpretation
    type: string
    description: Interpretation of the score (overt DIC or not)
---

# ISTH Criteria for Disseminated Intravascular Coagulation (DIC)

## Description
The ISTH DIC Score is a validated diagnostic algorithm for identifying overt disseminated intravascular coagulation (DIC). It evaluates four laboratory parameters: platelet count, fibrin-related markers (D-dimer or FDPs), prothrombin time prolongation, and fibrinogen level.

## Clinical Use Case
This score is used when a patient presents with clinical features suggestive of DIC (e.g., bleeding, thrombosis, organ dysfunction) and an underlying condition known to be associated with DIC (e.g., sepsis, trauma, malignancy, obstetric complications). It helps differentiate overt DIC from non-overt DIC and guides management decisions.

## Calculation Steps

### Step 1: Platelet Count Score
- >100 x10^9/L → 0 points
- 50–100 x10^9/L → 1 point
- <50 x10^9/L → 2 points

### Step 2: Fibrin-Related Marker Score (D-dimer or FDPs)
- No increase (within normal range) → 0 points
- Moderate increase (1–5x upper limit of normal) → 2 points
- Strong increase (>5x upper limit of normal) → 3 points

### Step 3: Prothrombin Time Prolongation Score
- Prolongation <3 seconds → 0 points
- Prolongation 3–6 seconds → 1 point
- Prolongation >6 seconds → 2 points

### Step 4: Fibrinogen Level Score
- >100 mg/dL → 0 points
- ≤100 mg/dL → 1 point

### Step 5: Total Score and Interpretation
- Total score ≥5 → Compatible with overt DIC
- Total score <5 → Not suggestive of overt DIC (repeat monitoring in 1–2 days recommended if clinical suspicion persists)

## Interpretation
- **Score ≥5**: Overt DIC — indicates established disseminated intravascular coagulation requiring prompt intervention
- **Score <5**: Non-overt DIC or no DIC — may require serial monitoring; consider alternative diagnoses

## How to Run
bash
python "ISTH Criteria for Disseminated Intravascular Coagulation (DIC)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Taylor FB Jr, Toh CH, Hoots WK, et al. Towards definition, clinical and laboratory criteria, and a scoring system for disseminated intravascular coagulation. Thromb Haemost. 2001;86(5):1327-1330.
- Levi M, Toh CH, Thachil J, Watson HG. Guidelines for the diagnosis and management of disseminated intravascular coagulation. Br J Haematol. 2009;145(1):24-33.