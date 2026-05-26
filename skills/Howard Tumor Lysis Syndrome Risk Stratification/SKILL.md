---
name: Howard Tumor Lysis Syndrome Risk Stratification
description: Stratifies patients into low, intermediate, or high risk for developing tumor lysis syndrome (TLS) based on cancer type, tumor burden, renal function, and laboratory values per the Cairo 2010 expert consensus and Howard 2011 NEJM review.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR database
outputs:
  - name: risk_level
    type: string
    description: TLS risk category (Low, Intermediate, or High)
  - name: risk_probability
    type: string
    description: Estimated TLS probability range (<1%, 1-5%, >5%)
  - name: howard_lab_tls
    type: boolean
    description: Whether patient meets Howard criteria for laboratory TLS at baseline
  - name: risk_factors
    type: object
    description: Dictionary of individual risk factor assessments
---

# Howard Tumor Lysis Syndrome Risk Stratification

## Description
This calculator stratifies patients into Low, Intermediate, or High risk for developing tumor lysis syndrome (TLS) based on the international expert consensus published by Cairo, Coiffier, Reiter, and Younes (Br J Haematol, 2010) and the practical approach described by Howard, Jones, and Pui (NEJM, 2011).

## Clinical Use Case
TLS risk assessment should be performed prior to initiating cytotoxic chemotherapy in patients with hematologic malignancies (especially Burkitt lymphoma/leukemia, ALL, AML, DLBCL, and other high-grade lymphomas) and in patients with solid tumors sensitive to chemotherapy. This assessment guides the intensity of prophylaxis, monitoring, and supportive care.

## Calculation Steps

### Step 1: Identify Cancer Type
Determine the specific cancer type from diagnostic records. Cancer types are classified by their inherent TLS risk:
- **High cell lysis potential**: Burkitt lymphoma/leukemia, ALL (WBC ≥100 or LDH ≥2x ULN), AML (WBC ≥100 or LDH ≥2x ULN)
- **Intermediate cell lysis potential**: DLBCL, other high-grade NHL, ALL/AML with lower tumor burden
- **Low cell lysis potential**: Low-grade NHL, CLL, CML, solid tumors, myeloma

### Step 2: Assess Tumor Burden
Evaluate the following tumor burden markers:
- **LDH level**: ≥2x ULN indicates high tumor proliferation
- **WBC count** (for leukemias): ≥25 or ≥100 x10^9/L
- **Bulky disease**: Nodal mass >7.5 cm (for lymphomas)
- **Stage**: Advanced (III/IV) vs early (I/II)

### Step 3: Assess Renal Function
- Normal renal function vs. renal dysfunction (creatinine >ULN, BUN >ULN)
- Renal involvement by tumor (hepatomegaly, splenomegaly, nephromegaly)

### Step 4: Assess Baseline Metabolites
- Uric acid >ULN
- Phosphorus >ULN
- Potassium >ULN

### Step 5: Determine Risk Level
Based on cancer type and the combination of risk factors:
- **HIGH risk**: Burkitt lymphoma/leukemia with LDH ≥2x ULN OR bulky disease OR advanced stage OR renal dysfunction; ALL/AML with WBC ≥100 or LDH ≥2x ULN; any cancer with renal dysfunction + elevated metabolites
- **INTERMEDIATE risk**: Burkitt lymphoma/leukemia without high-risk features; DLBCL with LDH ≥2x ULN or bulky disease; ALL/AML with moderate WBC elevation
- **LOW risk**: Low-grade NHL, CLL with alkylating agent only, most solid tumors, myeloma

### Howard Laboratory TLS Criteria
At baseline, check if ≥2 of the following are present simultaneously:
- Uric acid >8.0 mg/dL (adults)
- Potassium >6.0 mmol/L
- Phosphorus >4.5 mg/dL (adults)
- Corrected calcium <7.0 mg/dL

Corrected calcium = measured calcium + 0.8 × (4 − albumin)

## Interpretation
- **Low risk** (<1% TLS probability): IV hydration ± allopurinol; daily lab monitoring
- **Intermediate risk** (1-5% TLS probability): IV hydration + allopurinol or rasburicase; lab monitoring every 8-12 hours
- **High risk** (>5% TLS probability): IV hydration + rasburicase (first-line); continuous cardiac monitoring; lab monitoring every 4-6 hours; consider pre-phase chemotherapy; have dialysis access ready

## How to Run

python "Howard Tumor Lysis Syndrome Risk Stratification/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Cairo MS, Coiffier B, Reiter A, Younes A. Recommendations for the evaluation of risk and prophylaxis of tumour lysis syndrome (TLS) in adults and children with malignant diseases: an expert TLS panel consensus. Br J Haematol. 2010;149:578-586.
2. Howard SC, Jones DP, Pui CH. The Tumor Lysis Syndrome. N Engl J Med. 2011;364(19):1844-1854.
