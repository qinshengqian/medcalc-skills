---
name: Systemic Lupus Erythematosus Disease Activity Index 2000 (SLEDAI-2K)
description: Calculates the SLEDAI-2K score to quantify disease activity in systemic lupus erythematosus based on clinical and laboratory findings within the past 10 days.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to query the EHR database
outputs:
  - name: sledai_2k_score
    type: integer
    description: Total SLEDAI-2K score (range 0-105)
  - name: activity_category
    type: string
    description: Disease activity category based on score (No activity=0, Mild=1-5, Moderate=6-10, High=11-19, Very High≥20)
  - name: active_descriptors
    type: string
    description: List of SLEDAI-2K descriptors that are active/present
---

# Systemic Lupus Erythematosus Disease Activity Index 2000 (SLEDAI-2K)

## Description
The SLEDAI-2K is a validated instrument for measuring disease activity in systemic lupus erythematosus. It assesses 24 clinical and laboratory descriptors within the past 10 days, each weighted according to severity.

## Clinical Use Case
Used to quantify current SLE disease activity at a single time point. Essential for clinical trials, longitudinal disease monitoring, and treatment decisions. Helps differentiate mild versus severe disease flares.

## Calculation Steps
The SLEDAI-2K evaluates 24 descriptors grouped by weight:

### 8-point descriptors (Central Nervous System & Vasculitis)
1. **Seizure** – Recent onset, excluding metabolic, infectious, or drug-related causes
2. **Psychosis** – Altered reality testing, hallucinations, or incoherent thought
3. **Organic brain syndrome** – Altered consciousness, disorientation, or cognitive impairment
4. **Visual disturbance** – Retinal changes (cotton wool spots, retinal hemorrhages, serous exudates, or vasculitis)
5. **Cranial nerve disorder** – New onset sensory or motor neuropathy involving cranial nerves
6. **Lupus headache** – Severe, persistent headache unresponsive to narcotics
7. **Cerebrovascular accident** – New onset stroke (excluding atherosclerotic causes)
8. **Vasculitis** – Ulceration, gangrene, tender digital infarct, or biopsy-proven vasculitis

### 4-point descriptors (Musculoskeletal, Renal, Mucocutaneous, Serosal, Immunologic, Hematologic, Constitutional)
9. **Arthritis** – ≥2 joints with inflammation (effusion, tenderness, or warmth)
10. **Myositis** – Proximal muscle weakness or pain with elevated CPK or EMG/myositis on biopsy
11. **Urinary casts** – Heme-granular or RBC casts
12. **Hematuria** – >5 RBC/hpf (excluding infection, stone, or other cause)
13. **Proteinuria** – >0.5 g/24h (new onset or increase by ≥0.5g/24h)
14. **Pyuria** – >5 WBC/hpf (excluding infection)
15. **Rash** – Inflammatory type rash
16. **Alopecia** – Abnormal, diffuse hair loss
17. **Mucosal ulcers** – Oral or nasal ulcerations
18. **Pleurisy** – Pleuritic chest pain with rub, effusion, or pleural thickening
19. **Pericarditis** – Pericardial pain with rub, effusion, or ECG/echo confirmation
20. **Low complement** – C3, C4, or CH50 below the laboratory's normal range
21. **Increased DNA binding** – Anti-dsDNA above the laboratory's normal range
22. **Fever** – >38°C (excluding infectious cause)
23. **Thrombocytopenia** – Platelet count <100 × 10⁹/L (excluding drug cause)
24. **Leukopenia** – WBC <3 × 10⁹/L and/or lymphopenia <1 × 10⁹/L (excluding drug cause)

### Scoring
Total score = Sum of all weighted descriptor scores present.

### Activity Categories
| Score Range | Activity Level |
|-------------|---------------|
| 0 | No activity |
| 1–5 | Mild activity |
| 6–10 | Moderate activity |
| 11–19 | High activity |
| ≥20 | Very high activity |

## Data Sources from EHR
The calculation queries the following tables:
- `admission_record`: Chief complaints, present illness, physical examination, accessory examination
- `laboratory_result`: Anti-dsDNA, complement levels, CBC, urinalysis, CRP
- `examination_report`: Musculoskeletal exam, patient-reported outcomes
- `vital_signs`: Temperature, blood pressure
- `diagnostic_record`: Diagnosis information

## Interpretation
- A SLEDAI-2K score of 0 indicates no current disease activity
- Scores 1–5 indicate mild activity (typically arthritis, rash, serology alone)
- Scores 6–10 indicate moderate activity (may warrant treatment escalation)
- Scores 11–19 indicate high activity (significant organ involvement)
- Scores ≥20 indicate very high activity (severe multi-organ involvement, urgent treatment needed)

## References
1. Gladman DD, Ibañez D, Urowitz MB. Systemic lupus erythematosus disease activity index 2000. J Rheumatol. 2002;29(2):288-291.
2. Bombardier C, Gladman DD, Urowitz MB, et al. Derivation of the SLEDAI. A disease activity index for lupus patients. Arthritis Rheum. 1992;35(6):630-640.

## How to Run
bash
python "Systemic Lupus Erythematosus Disease Activity Index 2000 (SLEDAI-2K)/scripts/main.py" --patient_id <PATIENT_ID>
