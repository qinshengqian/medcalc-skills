---
name: Mutation-Enhanced International Prognostic Score System (MIPSS70/MIPSS70+)
description: Stratifies risk for patients with overt primary myelofibrosis (PMF) by integrating clinical, cytogenetic, and molecular mutation data. Use MIPSS70 when karyotype is unavailable; MIPSS70+ v2.0 when karyotype is available.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: mipss70_score
    type: integer
    description: The total MIPSS70 score (used when karyotype is unavailable)
  - name: mipss70_risk
    type: string
    description: MIPSS70 risk category (Low, Intermediate, High)
  - name: mipss70_plus_score
    type: integer
    description: The total MIPSS70+ v2.0 score (used when karyotype is available)
  - name: mipss70_plus_risk
    type: string
    description: MIPSS70+ v2.0 risk category (Very Low, Low, Intermediate, High, Very High)
  - name: calculator_used
    type: string
    description: Which calculator version was applied (MIPSS70 or MIPSS70+ v2.0)
---

# Mutation-Enhanced International Prognostic Score System (MIPSS70/MIPSS70+)

## Description
The Mutation-Enhanced International Prognostic Score System (MIPSS70/MIPSS70+) is a prognostic model for patients aged ≤70 years with overt primary myelofibrosis (PMF). It integrates clinical variables, cytogenetic findings, and molecular mutation data to stratify patients into risk categories with distinct overall survival expectations.

- **MIPSS70**: Applied when karyotype information is NOT available. Uses clinical variables and mutation data only.
- **MIPSS70+ v2.0**: Applied when karyotype information IS available. Incorporates cytogenetic risk, adjusts hemoglobin thresholds, and includes U2AF1 Q157 as an additional HMR mutation.

## Clinical Use Case
Used for transplant-age patients (≤70 years) with overt PMF to:
- Determine prognosis and expected survival
- Guide transplant timing and urgency
- Inform treatment strategy (conservative vs. aggressive)
- Complement other prognostic models (DIPSS, GIPSS)

## Calculation Steps

### MIPSS70 (without karyotype)
| Variable | Points |
|---|---|
| Hemoglobin <10 g/dL | +2 |
| Platelet count <100×10⁹/L | +1 |
| Leukocyte count >25×10⁹/L | +1 |
| Circulating blasts ≥2% | +1 |
| Bone marrow fibrosis grade ≥2 | +1 |
| Constitutional symptoms | +1 |
| Absence of CALR type 1-like mutation | +2 |
| Presence of ≥1 HMR mutation (ASXL1, EZH2, SRSF2, IDH1/2) | +2 |
| ≥2 HMR mutations | +1 |

**MIPSS70 Risk Categories:**
- Low risk (0 points): 5-year OS ~96%
- Intermediate risk (1-3 points): 5-year OS ~67%
- High risk (≥4 points): 5-year OS ~34%

### MIPSS70+ v2.0 (with karyotype)
| Variable | Points |
|---|---|
| Hemoglobin <10 g/dL | +2 |
| Platelet count <100×10⁹/L | +1 |
| Leukocyte count >25×10⁹/L | +1 |
| Circulating blasts ≥2% | +1 |
| Bone marrow fibrosis grade ≥2 | +1 |
| Constitutional symptoms | +1 |
| Absence of CALR type 1-like mutation | +2 |
| Presence of ≥1 HMR mutation (ASXL1, EZH2, SRSF2, IDH1/2, U2AF1 Q157) | +2 |
| ≥2 HMR mutations | +1 |
| Adverse karyotype | +2 |

**MIPSS70+ v2.0 Risk Categories:**
- Very Low risk (0 points): 5-year OS ~95%
- Low risk (1-2 points): 5-year OS ~91%
- Intermediate risk (3-4 points): 5-year OS ~66%
- High risk (5-6 points): 5-year OS ~34%
- Very High risk (≥7 points): 5-year OS ~<10%

### Adverse Karyotype Definition
Includes: complex karyotype (≥3 abnormalities), sole or with abnormalities of -7/del(7q), i(17q), -5/del(5q), 12p-, inv(3), or 11q23 rearrangement. Trisomy 8 and other single abnormalities without above lesions are also considered adverse in MIPSS70+ v2.0.

### Data Extraction from EHR
1. **Laboratory values**: Hemoglobin, platelet count, WBC, peripheral blood blasts from `laboratory_result` table
2. **Fibrosis grade**: From `examination_report` bone marrow pathology reports (reticulin stain)
3. **Constitutional symptoms**: Night sweats, weight loss (>10% in 12 months), unexplained fever from clinical history/examination reports
4. **Mutations**: JAK2, CALR, ASXL1, EZH2, SRSF2, IDH1/2, U2AF1 Q157 from `examination_report` molecular pathology reports
5. **Cytogenetics**: Karyotype from `examination_report` cytogenetics reports

## Interpretation
- **Very High / High risk**: Consider urgent referral for allogeneic stem cell transplant evaluation
- **Intermediate risk**: Discuss options including aggressive, experimental, or conservative management; monitor closely
- **Low / Very Low risk**: Consider conservative, symptom-directed treatment with regular follow-up

## References
1. Guglielmelli P, et al. MIPSS70: Mutation-Enhanced International Prognostic Score System for Transplantation-Age Patients With Primary Myelofibrosis. J Clin Oncol. 2018;36(4):310-318.
2. Tefferi A, et al. MIPSS70+ Version 2.0: Mutation and Karyotype-Enhanced International Prognostic Scoring System for Primary Myelofibrosis. J Clin Oncol. 2018;36(17):1769-1770.

## How to Run
bash
python "Mutation-Enhanced International Prognostic Score System (MIPSS70-MIPSS70+)/scripts/main.py" --patient_id <PATIENT_ID>
