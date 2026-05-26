---
name: UCLA Integrated Staging System (UISS) for Renal Cell Carcinoma (RCC)
description: Integrates TNM stage, Fuhrman nuclear grade, and ECOG performance status to stratify RCC patients into low, intermediate, or high-risk prognostic groups with estimated 5-year survival.
inputs:
  - name: t_stage
    type: string
    description: Pathologic T stage (T1, T1a, T1b, T2, T2a, T2b, T3, T3a, T3b, T3c, T4)
  - name: n_stage
    type: string
    description: Pathologic N stage (N0, N1, N2, Nx)
  - name: m_stage
    type: string
    description: Metastasis stage (M0, M1)
  - name: fuhrman_grade
    type: integer
    description: Fuhrman nuclear grade (I=1, II=2, III=3, IV=4)
  - name: ecog_ps
    type: integer
    description: ECOG Performance Status (0, 1, 2, 3, 4)
outputs:
  - name: disease_type
    type: string
    description: Whether disease is Localized (M0, N0) or Metastatic (M1 or N+)
  - name: risk_group
    type: string
    description: UISS risk group (Low, Intermediate, High)
  - name: five_year_survival_estimate
    type: string
    description: Estimated 5-year disease-specific survival based on risk group
---

# UCLA Integrated Staging System (UISS) for Renal Cell Carcinoma (RCC)

## Description
The UCLA Integrated Staging System (UISS) is a validated prognostic model that integrates three key clinicopathologic variables—TNM stage, Fuhrman nuclear grade, and ECOG performance status—to stratify patients with renal cell carcinoma into low, intermediate, or high-risk groups. It provides 5-year disease-specific survival estimates for both localized and metastatic RCC.

## Clinical Use Case
- Post-nephrectomy prognostication for patients with RCC
- Surveillance planning and intensity determination
- Adjuvant therapy decision-making (e.g., consideration of pembrolizumab in high-risk localized disease per KEYNOTE-564)
- Risk stratification for clinical trial enrollment

## Calculation Steps

### Step 1: Determine Disease Type
- **Localized**: Any T stage, N0, M0
- **Metastatic**: Any T stage with N1/N2 or M1

### Step 2: Apply Risk Stratification

#### For Localized RCC (N0, M0):
| T Stage | Fuhrman Grade | ECOG PS | Risk Group |
|---------|--------------|---------|------------|
| T1 | I–II | 0 | Low |
| T1 | I–II | ≥1 | Intermediate |
| T1 | III–IV | 0 | Intermediate |
| T1 | III–IV | ≥1 | High |
| T2 | I–II | 0 | Intermediate |
| T2 | I–II | ≥1 | High |
| T2 | III–IV | Any | High |
| T3 | Any | Any | High |
| T4 | Any | Any | High |

#### For Metastatic RCC (N+ or M1):
| Fuhrman Grade | ECOG PS | Risk Group |
|--------------|---------|------------|
| I–II | 0 | Low |
| I–II | ≥1 | Intermediate |
| III–IV | 0 | Intermediate |
| III–IV | ≥1 | High |

### Step 3: Apply 5-Year Survival Estimates

#### Localized RCC:
- Low risk: ~90%
- Intermediate risk: ~62%
- High risk: ~42%

#### Metastatic RCC:
- Low risk: ~32%
- Intermediate risk: ~19%
- High risk: ~0%

## Interpretation
- **Low risk**: Favorable prognosis; standard surveillance protocols may suffice
- **Intermediate risk**: Moderate prognosis; closer surveillance and consideration of adjuvant therapy in clinical trials
- **High risk (localized)**: Poor prognosis; adjuvant therapy (e.g., pembrolizumab per KEYNOTE-564) should be strongly considered; intensive surveillance warranted
- **High risk (metastatic)**: Very poor prognosis; systemic therapy required; clinical trial enrollment recommended

## How to Run
bash
python "UCLA Integrated Staging System (UISS) for Renal Cell Carcinoma (RCC)/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Zisman A, Pantuck AJ, Dorey F, et al. Improved prognostication of renal cell carcinoma using an integrated staging system. J Clin Oncol. 2001;19(6):1649-1657.
2. Patard JJ, Kim HL, Lam JS, et al. Use of the University of California Los Angeles integrated staging system to predict survival in renal cell carcinoma: an international multicenter study. J Clin Oncol. 2004;22(16):3316-3322.
3. Cindolo L, Patard JJ, Chiodini P, et al. Comparison of predictive accuracy of four prognostic models for nonmetastatic renal cell carcinoma after nephrectomy: a multicenter European study. Cancer. 2005;104(7):1362-1371.
4. Choueiri TK, Tomczak P, Park SH, et al. Adjuvant Pembrolizumab after Nephrectomy in Renal-Cell Carcinoma (KEYNOTE-564). N Engl J Med. 2021;385(8):683-694.