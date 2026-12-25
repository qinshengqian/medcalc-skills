---
name: Drug Resistance in Pneumonia (DRIP) Score
description: Predicts risk for community-acquired pneumonia due to drug-resistant pathogens (CAP-DRP).
inputs:
  - name: antibiotic_use_60_days
    type: boolean
    description: Antibiotic use within 60 days
  - name: long_term_care_resident
    type: boolean
    description: Long term care resident (not including assisted living or group home)
  - name: tube_feeding
    type: boolean
    description: Tube feeding (NG, nasojejunal, or PEG)
  - name: prior_drug_resistant_pneumonia_1_year
    type: boolean
    description: Prior drug-resistant pneumonia diagnosis within 1 year
  - name: hospitalization_60_days
    type: boolean
    description: Hospitalization within 60 days
  - name: chronic_pulmonary_disease
    type: boolean
    description: Chronic pulmonary disease
  - name: poor_functional_status
    type: boolean
    description: Poor functional status (Karnofsky Performance Status <70 or non-ambulatory)
  - name: h2_blocker_or_ppi
    type: boolean
    description: H2 blocker or PPI within 14 days
  - name: active_wound_care
    type: boolean
    description: Active wound care at time of admission
  - name: mrsa_colonization_1_year
    type: boolean
    description: MRSA colonization within 1 year
outputs:
  - name: drip_score
    type: integer
    description: Total DRIP score (0-10)
  - name: risk_category
    type: string
    description: Risk category (Low risk <4, High risk >=4)
---

# Drug Resistance in Pneumonia (DRIP) Score

## Description
The DRIP Score predicts risk for community-acquired pneumonia due to drug-resistant pathogens (CAP-DRP). It was developed as an improvement over HCAP criteria to more accurately identify patients who require broad-spectrum antibiotic coverage while avoiding unnecessary use of extended-spectrum antibiotics in low-risk patients.

## Clinical Use Case
Used in patients presenting with community-acquired pneumonia to determine whether empiric broad-spectrum antibiotics are warranted to cover drug-resistant pathogens such as MRSA and Pseudomonas aeruginosa. The score helps balance effective treatment with antibiotic stewardship.

## Calculation Steps

### Major Risk Factors (2 points each)
1. **Antibiotic use within 60 days** – Yes = +2, No = 0
2. **Long term care resident** (not including assisted living or group home facilities) – Yes = +2, No = 0
3. **Tube feeding** (NG, nasojejunal, or PEG) – Yes = +2, No = 0
4. **Prior drug-resistant pneumonia diagnosis within 1 year** – Yes = +2, No = 0

### Minor Risk Factors (1 point each)
5. **Hospitalization within 60 days** – Yes = +1, No = 0
6. **Chronic pulmonary disease** – Yes = +1, No = 0
7. **Poor functional status** (Karnofsky Performance Status <70 or non-ambulatory status) – Yes = +1, No = 0
8. **H2 blocker or PPI within 14 days** – Yes = +1, No = 0
9. **Active wound care at time of admission** – Yes = +1, No = 0
10. **MRSA colonization within 1 year** – Yes = +1, No = 0

**Total DRIP Score** = Sum of all major and minor risk factor points (range: 0–10)

## Interpretation
- **Score <4**: Low risk for drug-resistant pneumonia. Consider treating without extended-spectrum antibiotics.
- **Score ≥4**: High risk for drug-resistant pneumonia. More likely to require broad-spectrum antibiotic coverage.

## References
- Webb BJ, et al. Derivation and Multicenter Validation of the Drug Resistance in Pneumonia Score. Antimicrobial Agents and Chemotherapy. 2016;60(4):2652-2663.
- Oliver MB, et al. Validation of a Community-Acquired Pneumonia Score To Predict Drug-Resistant Pathogen Risk. Antimicrobial Agents and Chemotherapy. 2021;65(2):e01482-20.

## How to Run
bash
python "Drug Resistance in Pneumonia (DRIP) Score/scripts/main.py" --patient_id <PATIENT_ID>
