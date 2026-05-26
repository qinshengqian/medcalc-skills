---
name: Central Nervous System International Prognostic Index (CNS-IPI)
description: Predicts the risk of central nervous system (CNS) relapse in patients with diffuse large B-cell lymphoma (DLBCL) treated with R-CHOP or equivalent chemotherapy.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: cns_ipi_score
    type: integer
    description: The total CNS-IPI score (0-6)
  - name: risk_category
    type: string
    description: Risk category (Low, Intermediate, or High)
  - name: cns_relapse_risk_2yr
    type: float
    description: Estimated 2-year CNS relapse risk percentage
---

# Central Nervous System International Prognostic Index (CNS-IPI)

## Description
The CNS-IPI is a clinical prediction model developed to estimate the risk of central nervous system (CNS) relapse in patients with diffuse large B-cell lymphoma (DLBCL) treated with R-CHOP or equivalent chemoimmunotherapy. It was derived from a large international cohort and validated across multiple datasets.

## Clinical Use Case
This calculator should be used at the time of initial diagnosis of DLBCL to:
- Identify patients at high risk for CNS relapse who may benefit from CNS prophylaxis
- Guide discussions about treatment intensity and goals
- Inform decisions about CNS-directed preventive strategies (e.g., intrathecal chemotherapy, high-dose methotrexate)

## Calculation Steps
The CNS-IPI assigns 1 point for each of the following 6 risk factors:

1. **Age >60 years** — Based on patient age at diagnosis
2. **Elevated LDH** — Serum LDH above the upper limit of normal
3. **ECOG Performance Status ≥2** — Eastern Cooperative Oncology Group performance status
4. **Ann Arbor Stage III/IV** — Advanced stage disease
5. **Extranodal involvement >1 site** — More than one extranodal site of disease
6. **Kidney and/or adrenal gland involvement** — Specific high-risk extranodal sites

**Total Score** = Sum of all 6 components (range 0-6)

## Interpretation

| CNS-IPI Score | Risk Category | 2-Year CNS Relapse Rate |
|---------------|---------------|------------------------|
| 0-1           | Low           | ~0.6%                  |
| 2-3           | Intermediate  | ~3.4%                  |
| 4-6           | High          | ~10.2%                 |

### Clinical Implications
- **Low risk (0-1)**: CNS prophylaxis generally not indicated; routine surveillance sufficient
- **Intermediate risk (2-3)**: Consider CNS prophylaxis, especially if additional high-risk features present (e.g., specific extranodal sites, dual-expressor phenotype)
- **High risk (4-6)**: CNS prophylaxis strongly recommended; consider high-dose methotrexate-based systemic prophylaxis or intrathecal therapy

## How to Run
bash
python "Central Nervous System International Prognostic Index (CNS-IPI)/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Schmitz N, Zeynalova S, Glass B, et al. CNS International Prognostic Index: a risk model for CNS relapse in patients with diffuse large B-cell lymphoma treated with R-CHOP. J Clin Oncol. 2016;34(26):3150-3156.
2. HOVON/LLSC/UKNCRI, German High-Grade Lymphoma Study Group, and Nordic Lymphoma Group validation studies.