---
name: Pediatric Crohn's Disease Activity Index (PCDAI)
description: Stratifies severity of Crohn's disease in pediatric patients (≤19 years) using history, physical examination, and laboratory data
inputs:
  - name: patient_id
    type: string
    description: Patient identifier used to query EHR data
outputs:
  - name: pcdai_score
    type: integer
    description: Total PCDAI score (0-75)
  - name: severity
    type: string
    description: Disease severity classification (Inactive, Mild, Moderate, Severe)
---

# Pediatric Crohn's Disease Activity Index (PCDAI)

## Description
The PCDAI is a validated, standardized tool for assessing disease activity in pediatric patients (≤19 years) with Crohn's disease. It integrates subjective history, objective physical examination findings, and laboratory results to produce a composite severity score.

## Clinical Use Case
Used in pediatric gastroenterology to:
- Quantify current disease activity at diagnosis or during follow-up
- Guide treatment escalation decisions (step-up therapy)
- Monitor response to therapy over time
- Serve as a primary endpoint in clinical trials

## Calculation Steps

### 1. History Component (max 30 points)

| Item | 0 points | 5 points | 10 points |
|------|----------|----------|------------|
| Abdominal pain | None | Mild (does not interfere with activities) | Moderate/Severe (daily, longer lasting, affects activities, nocturnal) |
| Stools per day | 0–1 liquid, no blood | 2–5 liquid or ≤2 semi-formed with small blood | ≥6 liquid, gross blood, or nocturnal diarrhea |
| General well-being | Well (no limitation) | Below par (occasional difficulty in age-appropriate activities) | Very poor (frequent limitation of activity) |

### 2. Examination Component (max 30 points)

| Item | 0 points | 5 points | 10 points |
|------|----------|----------|------------|
| Weight | Gain, voluntary stable, or voluntary loss | Involuntarily stable or loss 1–9% | Loss ≥10% |
| Height at diagnosis/follow-up | <1 channel decrease (or height velocity ≥ -1SD) | Channel decrease ≥1 and <2 (or height velocity <-1SD and >-2SD) | ≥2 channel decrease (or height velocity ≤-2SD) |
| Abdomen | No tenderness, no mass | Tenderness, or mass without tenderness | Tenderness with involuntary guarding, or definite mass |
| Peri-rectal disease | None or asymptomatic tags | 1–2 indolent fistulae, scant drainage, no tenderness | Active fistula, drainage, tenderness, or abscess |
| Extra-intestinal manifestations* | None | 1 | ≥2 |

*Fever ≥38.5°C for 3 days over past week, arthritis, uveitis, erythema nodosum, or pyoderma gangrenosum

### 3. Laboratory Component (max 15 points)

**Hematocrit** (age- and sex-dependent):
| Age/Sex | 0 points | 5 points | 10 points |
|---------|----------|----------|------------|
| Males 1–10 yrs | ≥33% | 28–32% | <28% |
| Males 11–18 yrs | ≥35% | 30–34% | <30% |
| Females 1–18 yrs | ≥36% | 31–35% | <31% |

**ESR**: 0 if ≤20, +5 if 21–49, +10 if ≥50 mm/hr

**Albumin**: 0 if ≥3.5, +5 if 3.0–3.4, +10 if <3.0 g/dL

### Total Score = History + Examination + Laboratory (range 0–75)

## Interpretation

| Score Range | Severity |
|-------------|----------|
| 0–10 | Inactive disease / Remission |
| 11–30 | Mild disease |
| 31–40 | Moderate disease |
| 41–75 | Severe disease |

## Data Sources (EHR)
- **patient_information**: Sex, birth_date (for age)
- **vital_signs**: Weight, height, defecate_frequency
- **laboratory_result**: Hematocrit, ESR, Albumin
- **examination_report**: Abdominal findings, perianal findings, extraintestinal manifestations, medical history
- **diagnostic_record**: Confirmed diagnoses for extraintestinal manifestations

## How to Run
bash
python "Pediatric Crohn's Disease Activity Index (PCDAI)/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Hyams JS, et al. Development and validation of a pediatric Crohn's disease activity index. J Pediatr Gastroenterol Nutr. 1991;12(4):439-447.
2. Turner D, et al. Mathematical weighting of the pediatric Crohn's disease activity index (PCDAI) and comparison with its other short versions. Inflamm Bowel Dis. 2012;18(1):55-61.
3. MDCalc: Pediatric Crohn's Disease Activity Index (PCDAI). https://www.mdcalc.com/calc/3907/pediatric-crohns-disease-activity-index-pcdai