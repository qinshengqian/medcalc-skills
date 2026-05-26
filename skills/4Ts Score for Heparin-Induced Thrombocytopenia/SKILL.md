---
name: 4Ts Score for Heparin-Induced Thrombocytopenia
description: Clinical scoring system to estimate the pretest probability of heparin-induced thrombocytopenia (HIT) based on thrombocytopenia severity, timing of onset, thrombosis or other sequelae, and alternative causes of thrombocytopenia.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
  - name: clinical_peak_platelet
    type: float
    description: Optional override for peak platelet count if clinical data shows a higher peak than available in database records
  - name: heparin_days
    type: integer
    description: Optional override for number of days on heparin when order timestamps are unavailable
outputs:
  - name: thrombocytopenia_score
    type: integer
    description: Score component for degree of platelet fall (0-2)
  - name: timing_score
    type: integer
    description: Score component for timing of platelet fall onset relative to heparin exposure (0-2)
  - name: thrombosis_score
    type: integer
    description: Score component for thrombosis or other sequelae (0-2)
  - name: other_causes_score
    type: integer
    description: Score component for other causes of thrombocytopenia (0-2)
  - name: total_score
    type: integer
    description: Sum of all four components (0-8)
  - name: probability
    type: string
    description: Pretest probability category (Low/Intermediate/High)
---

# 4Ts Score for Heparin-Induced Thrombocytopenia

## Description
The 4Ts Score is a validated clinical prediction rule used to estimate the pretest probability of heparin-induced thrombocytopenia (HIT). HIT is a potentially life-threatening adverse drug reaction caused by heparin-dependent antibodies that activate platelets, leading to thrombocytopenia and a prothrombotic state.

## Clinical Use Case
This score is used when a patient on heparin therapy develops thrombocytopenia and HIT is being considered in the differential diagnosis. It helps clinicians decide whether to stop heparin, initiate alternative anticoagulation, and order confirmatory laboratory testing.

## Calculation Steps

### 1. Thrombocytopenia (Degree of Platelet Fall)
- **2 points**: Platelet count fall >50% AND platelet nadir ≥20 × 10⁹/L
- **1 point**: Platelet count fall 30-50% OR platelet nadir 10-19 × 10⁹/L
- **0 points**: Platelet count fall <30% OR platelet nadir <10 × 10⁹/L

### 2. Timing (of Platelet Count Fall or Other Sequelae)
- **2 points**: Clear onset between days 5-10 of heparin exposure, or ≤1 day (if prior heparin exposure within 30 days)
- **1 point**: Consistent with days 5-10 but not clear (e.g., missing platelet counts); or ≤1 day with prior heparin exposure >30 days ago; or platelet fall after day 10
- **0 points**: Platelet count fall ≤4 days without prior heparin exposure

### 3. Thrombosis or Other Sequelae
- **2 points**: New confirmed thrombosis (venous or arterial); skin necrosis at heparin injection site; or acute systemic reaction after heparin bolus
- **1 point**: Progressive or recurrent thrombosis; erythematous skin lesions at heparin injection sites; suspected thrombosis (not yet confirmed)
- **0 points**: None

### 4. Other Causes for Thrombocytopenia
- **2 points**: No alternative explanation for platelet count fall is apparent
- **1 point**: Possible other cause is evident (e.g., sepsis without proven DIC, other drugs, post-surgical)
- **0 points**: Definite other cause is present (e.g., proven DIC, chemotherapy, platelet consumption from bleeding)

### Total Score Interpretation
- **6-8 points**: High probability (≥80% risk of HIT)
- **4-5 points**: Intermediate probability (5-80% risk of HIT)
- **0-3 points**: Low probability (<5% risk of HIT)

## Interpretation
- **High probability (6-8)**: Stop all heparin immediately. Start alternative non-heparin anticoagulant (e.g., argatroban, bivalirudin, fondaparinux). Order HIT antibody testing (anti-PF4/heparin ELISA and/or serotonin release assay).
- **Intermediate probability (4-5)**: Consider stopping heparin and starting alternative anticoagulant pending test results. Order HIT antibody testing.
- **Low probability (0-3)**: HIT unlikely; continue heparin if clinically indicated. Testing may not be necessary.

## References
- Lo GK, Juhl D, Warkentin TE, Sigouin CS, Eichler P, Greinacher A. Evaluation of pretest clinical score (4 Ts) for the diagnosis of heparin-induced thrombocytopenia in two clinical settings. J Thromb Haemost. 2006;4(4):759-765.
- Warkentin TE, Heddle NM. Laboratory diagnosis of immune heparin-induced thrombocytopenia. Curr Hematol Rep. 2003;2(2):148-157.

## How to Run
bash
python "4Ts Score for Heparin-Induced Thrombocytopenia/scripts/main.py" --patient_id <PATIENT_ID>
# With clinical peak platelet override:
python "4Ts Score for Heparin-Induced Thrombocytopenia/scripts/main.py" --patient_id <PATIENT_ID> --clinical_peak_platelet 245
# With heparin days override (when order timestamps are unavailable):
python "4Ts Score for Heparin-Induced Thrombocytopenia/scripts/main.py" --patient_id <PATIENT_ID> --clinical_peak_platelet 245 --heparin_days 6

