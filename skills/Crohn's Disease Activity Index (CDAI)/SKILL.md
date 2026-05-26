---
name: Crohn's Disease Activity Index (CDAI)
description: Calculates the CDAI score to determine current severity of Crohn's disease based on symptoms, labs, and physical findings over the past 7 days.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: cdai_score
    type: float
    description: The calculated CDAI score (range 0-600)
  - name: severity
    type: string
    description: Disease severity classification (remission, mild, moderate, severe)
---

# Crohn's Disease Activity Index (CDAI)

## Description
The Crohn's Disease Activity Index (CDAI) is the de facto gold standard for quantifying disease activity in Crohn's disease. It was developed by Best et al. (1976) and is used worldwide in clinical trials and practice to assess disease severity and monitor treatment response.

## Clinical Use Case
- Assessing current disease activity in adult and adolescent Crohn's disease patients (age ≥16)
- Determining whether to escalate or de-escalate therapy
- Monitoring treatment response over time
- Used in clinical trials as a primary endpoint measure

## Calculation Steps

The CDAI is calculated from 8 variables based on the past 7 days:

### Step 1: Gather the 8 CDAI Variables
1. **X₁ - Liquid/soft stools**: Total number of liquid or soft stools over the past 7 days
2. **X₂ - Abdominal pain**: Average daily rating (0=none, 1=mild, 2=moderate, 3=severe)
3. **X₃ - General well-being**: Average daily rating (0=generally well, 1=slightly under par, 2=poor, 3=very poor, 4=terrible)
4. **X₄ - Extraintestinal complications**: Count of present findings from: arthritis/arthralgias, iritis/uveitis, erythema nodosum/pyoderma gangrenosum/aphthous stomatitis, anal fissure/fistula/abscess, other fistula, fever >100°F/37.8°C
5. **X₅ - Abdominal mass**: 0=no, 2=questionable, 5=definite
6. **X₆ - Hematocrit deviation**: (47 - Hct%) for males or (42 - Hct%) for females; only if positive (otherwise 0)
7. **X₇ - Weight deviation**: 100 × (1 - current weight/standard weight); only if positive (otherwise 0)
8. **X₈ - Anti-diarrhea drug use**: 0=no, 1=yes

### Step 2: Apply the CDAI Formula

CDAI = 2×X₁ + 5×X₂ + 7×X₃ + 20×X₄ + 30×X₅ + 10×X₆ + 6×X₇ + 6.5×X₈


### Step 3: Interpret the Score
| Score Range | Severity |
|-------------|----------|
| < 150       | Remission (clinical quiescence) |
| 150–219     | Mildly active disease |
| 220–450     | Moderately active disease |
| > 450       | Severely active disease |

## Data Sources from EHR
- **patient_information**: Sex (for hematocrit deviation calculation)
- **vital_signs**: Weight, temperature, defecate_frequency
- **laboratory_result**: Hematocrit value
- **examination_report**: Medical history (symptom diary, anti-diarrheal use), exam findings (abdominal mass, extraintestinal manifestations, perianal findings)
- **diagnostic_record**: Diagnoses for extraintestinal complications

## How to Run
bash
python "Crohn's Disease Activity Index (CDAI)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Best WR, Becktel JM, Singleton JW, Kern F Jr. Development of a Crohn's disease activity index. National Cooperative Crohn's Disease Study. Gastroenterology. 1976;70(3):439-444.
- MDCalc: https://www.mdcalc.com/calc/3318/crohns-disease-activity-index-cdai
