---
name: Systemic Lupus Erythematosus Disease Activity Index 2000 (SLEDAI-2K)
description: Calculates SLEDAI-2K score to quantify current disease activity in systemic lupus erythematosus based on 24 clinical and laboratory descriptors across 9 organ systems.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier used to query EHR data for clinical and laboratory findings
outputs:
  - name: sledai_2k_score
    type: integer
    description: Total SLEDAI-2K score (range 0-105)
  - name: disease_activity_category
    type: string
    description: Category of disease activity based on score - No activity (0), Mild (1-5), Moderate (6-10), High (11-19), Very High (>=20)
  - name: component_scores
    type: object
    description: Breakdown of individual SLEDAI-2K component scores
---

# Systemic Lupus Erythematosus Disease Activity Index 2000 (SLEDAI-2K)

## Description
The SLEDAI-2K is a validated instrument for measuring disease activity in systemic lupus erythematosus. It assesses 24 clinical and laboratory descriptors across 9 organ systems present within the last 30 days (or since last assessment). It is a modification of the original SLEDAI that allows persistent findings (e.g., proteinuria, rash) to be scored even if they are not new.

## Clinical Use Case
Used to quantify current SLE disease activity at a single point in time. Essential for:
- Assessing response to therapy
- Guiding treatment decisions
- Standardizing disease activity in clinical trials
- Identifying patients with mild vs. moderate vs. severe disease

## Calculation Steps

### SLEDAI-2K Component Weights and Definitions

**8-point items (each scores 8 if present):**
1. Seizure - Recent onset, excluding metabolic, infection, or drug causes
2. Psychosis - Altered reality testing, including hallucinations and/or delusions
3. Organic brain syndrome - Altered consciousness with impaired cognition, excluding metabolic causes
4. Visual disturbance - Retinal changes from SLE, excluding hypertensive or diabetic changes
5. Cranial nerve disorder - New CNS-related cranial nerve neuropathy
6. Lupus headache - Severe persistent headache, may be migrainous, unresponsive to narcotics
7. Cerebrovascular accident (CVA) - New cerebrovascular accident, excluding atherosclerosis
8. Vasculitis - Ulceration, gangrene, tender finger infarcts, or biopsy-proven vasculitis

**4-point items (each scores 4 if present):**
9. Arthritis - ≥2 joints with synovitis/effusion
10. Myositis - Proximal muscle weakness with elevated CK/aldolase, or EMG or biopsy consistent with myositis
11. Urinary casts - Granular or cellular casts
12. Hematuria - >5 RBC/hpf, excluding infection or stone
13. Proteinuria - >0.5 g/24h or 3+ on dipstick (new or increasing)
14. Pyuria - >5 WBC/hpf, excluding infection

**2-point items (each scores 2 if present):**
15. Rash - Inflammatory type rash
16. Alopecia - Abnormal, diffuse hair loss
17. Mucosal ulcers - Oral or nasal ulcers
18. Pleurisy - Pleuritic chest pain with pleural rub or effusion, or pleural thickening
19. Pericarditis - Pericardial pain with rub, effusion, or ECG/echo confirmation
20. Low complement - Decreased C3, C4, or CH50
21. Increased DNA binding - Elevated anti-dsDNA by any assay

**1-point items (each scores 1 if present):**
22. Fever - >38°C, excluding infection
23. Thrombocytopenia - Platelets <100,000/cu mm, excluding drug causes
24. Leukopenia - WBC <3,000/cu mm, excluding drug causes

### Total Score
Sum of all applicable component weights. Range: 0-105.

### Disease Activity Categories
- No activity: Score = 0
- Mild activity: Score 1-5
- Moderate activity: Score 6-10
- High activity: Score 11-19
- Very high activity: Score ≥20

## Interpretation
- A SLEDAI-2K score of 0 indicates no current disease activity
- Scores 1-5 suggest mild disease activity, often manageable with conservative therapy
- Scores 6-10 indicate moderate activity, typically requiring treatment adjustment
- Scores ≥11 represent severe disease activity requiring aggressive immunosuppressive therapy
- The index is weighted so that major organ involvement (CNS, renal, vasculitis) contributes more heavily

## References
1. Gladman DD, Ibanez D, Urowitz MB. Systemic lupus erythematosus disease activity index 2000. J Rheumatol. 2002;29(2):288-291.
2. Bombardier C, Gladman DD, Urowitz MB, et al. Derivation of the SLEDAI. A disease activity index for lupus patients. The Committee on Prognosis Studies in SLE. Arthritis Rheum. 1992;35(6):630-640.

## How to Run

python SLEDAI-2K/scripts/main.py --patient_id <PATIENT_ID>
