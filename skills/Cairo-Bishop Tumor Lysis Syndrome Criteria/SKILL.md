---
name: Cairo-Bishop Tumor Lysis Syndrome Criteria
description: Classifies tumor lysis syndrome into Laboratory TLS and Clinical TLS based on Cairo-Bishop criteria using uric acid, potassium, phosphorus, calcium, creatinine, and clinical symptoms.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier used to retrieve lab results from EHR
outputs:
  - name: laboratory_tls
    type: string
    description: Whether Laboratory TLS criteria are met (Yes/No) and which criteria are satisfied
  - name: clinical_tls
    type: string
    description: Whether Clinical TLS criteria are met (Yes/No) and which clinical criteria are satisfied
  - name: criteria_details
    type: string
    description: Detailed breakdown of each Cairo-Bishop criterion with values and thresholds
---

# Cairo-Bishop Tumor Lysis Syndrome Criteria

## Description
The Cairo-Bishop criteria are the standard classification system for tumor lysis syndrome (TLS), distinguishing between **Laboratory TLS** (metabolic derangements alone) and **Clinical TLS** (metabolic derangements plus clinical sequelae). This distinction is critical for guiding management intensity—from close observation to ICU admission and renal replacement therapy.

## Clinical Use Case
Used in patients receiving cytotoxic chemotherapy for high-risk malignancies (e.g., Burkitt lymphoma, ALL, bulky aggressive lymphomas) to:
- Formally diagnose Laboratory TLS and Clinical TLS
- Guide escalation of monitoring and prophylaxis
- Determine need for ICU-level care or renal replacement therapy
- Distinguish lab abnormalities from clinically significant TLS

## Calculation Steps

### Step 1: Identify Baseline and Post-Treatment Values
Retrieve pre-chemotherapy (baseline) and post-chemotherapy lab values for:
- Uric acid (mg/dL)
- Potassium (mEq/L)
- Phosphorus (mg/dL)
- Calcium (mg/dL)
- Creatinine (mg/dL)

### Step 2: Assess Laboratory TLS Criteria
Laboratory TLS requires **≥2 of the following** (within 3 days before to 7 days after cytotoxic therapy):

| Criterion | Absolute Threshold | OR 25% Change from Baseline |
|-----------|-------------------|----------------------------|
| Uric Acid | ≥8 mg/dL | ≥25% increase |
| Potassium | ≥6.0 mEq/L | ≥25% increase |
| Phosphorus | ≥4.5 mg/dL | ≥25% increase |
| Calcium | ≤7.0 mg/dL | ≥25% decrease |

### Step 3: Assess Clinical TLS Criteria
Clinical TLS = Laboratory TLS **PLUS** ≥1 of the following:

| Criterion | Definition |
|-----------|------------|
| Cardiac | Arrhythmia or sudden death attributable to TLS |
| Neurologic | Seizure attributable to TLS |
| Renal (AKI) | Creatinine ≥1.5× ULN OR ≥0.5 mg/dL rise from baseline |
| Death | Death attributable to TLS |

### Step 4: Classification
- **No TLS**: <2 laboratory criteria met
- **Laboratory TLS only**: ≥2 laboratory criteria met, no clinical criteria
- **Clinical TLS**: Laboratory TLS + ≥1 clinical criterion

## Interpretation
- **Laboratory TLS**: Requires aggressive medical management (hydration, uric acid-lowering therapy, close monitoring) but may not need ICU-level care if stable
- **Clinical TLS**: Warrants ICU-level monitoring, consideration of renal replacement therapy, and aggressive correction of metabolic derangements
- **AKI component**: Particularly important as it both defines Clinical TLS and limits the effectiveness of medical management, often necessitating dialysis

## References
- Cairo MS, Bishop M. Tumour lysis syndrome: new therapeutic strategies and classification. Br J Haematol. 2004;127(1):3-11.
- Howard SC, Jones DP, Pui CH. The tumor lysis syndrome. N Engl J Med. 2011;364(19):1844-1854.

## How to Run

python "Cairo-Bishop Tumor Lysis Syndrome Criteria/scripts/main.py" --patient_id <PATIENT_ID>
