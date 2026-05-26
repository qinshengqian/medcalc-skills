---
name: Rai Staging System for Chronic Lymphocytic Leukemia (CLL)
description: Stages CLL based on lymphocytosis, lymphadenopathy, hepatosplenomegaly, anemia, and thrombocytopenia
inputs:
  - name: lymphadenopathy
    type: boolean
    description: Presence of palpable lymphadenopathy
  - name: hepatosplenomegaly
    type: boolean
    description: Presence of hepatomegaly and/or splenomegaly
  - name: hemoglobin
    type: float
    description: Hemoglobin level in g/dL
  - name: platelets
    type: float
    description: Platelet count in 10^9/L
  - name: lymphocytosis
    type: boolean
    description: Presence of absolute lymphocytosis (>5 × 10^9/L B-lymphocytes)
outputs:
  - name: rai_stage
    type: string
    description: Rai stage (0, I, II, III, IV)
  - name: risk_category
    type: string
    description: Risk category (Low, Intermediate, High)
---

# Rai Staging System for Chronic Lymphocytic Leukemia (CLL)

## Description
The Rai staging system is a clinical staging system for chronic lymphocytic leukemia (CLL) that classifies patients based on the extent of disease at diagnosis. It evaluates five parameters: lymphocytosis, lymphadenopathy, hepatomegaly and/or splenomegaly, anemia, and thrombocytopenia.

## Clinical Use Case
Used at initial diagnosis of CLL to determine disease stage, estimate prognosis, and guide treatment decisions.

## Calculation Steps
1. Confirm B-lymphocytosis (absolute lymphocyte count ≥5 × 10⁹/L with CLL immunophenotype)
2. Assess for lymphadenopathy (palpable on physical exam)
3. Assess for hepatomegaly and/or splenomegaly (palpable on physical exam)
4. Check hemoglobin level (anemia defined as <11 g/dL, NOT due to autoimmune hemolysis)
5. Check platelet count (thrombocytopenia defined as <100 × 10⁹/L, NOT due to autoimmune destruction)
6. Assign stage based on the HIGHEST criterion met:
   - **Stage 0**: Lymphocytosis only
   - **Stage I**: Lymphocytosis + lymphadenopathy
   - **Stage II**: Lymphocytosis + hepatomegaly and/or splenomegaly (± lymphadenopathy)
   - **Stage III**: Lymphocytosis + anemia (Hb <11 g/dL) (± lymphadenopathy ± hepatosplenomegaly)
   - **Stage IV**: Lymphocytosis + thrombocytopenia (platelets <100 × 10⁹/L) (± lymphadenopathy ± hepatosplenomegaly)
7. Assign risk category:
   - **Low risk**: Stage 0
   - **Intermediate risk**: Stages I and II
   - **High risk**: Stages III and IV

## Interpretation
- **Stage 0 (Low risk)**: Median survival >10 years; usually observed without treatment
- **Stage I (Intermediate risk)**: Median survival ~7-9 years; treatment if symptomatic
- **Stage II (Intermediate risk)**: Median survival ~5-7 years; treatment if symptomatic
- **Stage III (High risk)**: Median survival ~3-5 years; treatment usually indicated
- **Stage IV (High risk)**: Median survival ~1-3 years; treatment usually indicated

## References
- Rai KR, et al. Clinical staging of chronic lymphocytic leukemia. Blood. 1975;46(2):219-234.
- NCCN Clinical Practice Guidelines in Oncology: Chronic Lymphocytic Leukemia/Small Lymphocytic Lymphoma.

## How to Run
bash
python "Rai Staging System for Chronic Lymphocytic Leukemia (CLL)/scripts/main.py" --patient_id <PATIENT_ID>
