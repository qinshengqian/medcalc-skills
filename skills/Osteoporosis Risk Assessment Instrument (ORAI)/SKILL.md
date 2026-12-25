---
name: Osteoporosis Risk Assessment Instrument (ORAI)
description: Identifies postmenopausal women at risk for osteoporosis and recommends bone densitometry based on age, weight, and current estrogen use.
inputs:
  - name: age
    type: integer
    description: Patient age in years (must be 45 or older)
  - name: weight_kg
    type: float
    description: Patient weight in kilograms
  - name: current_estrogen_use
    type: boolean
    description: Whether the patient is currently on estrogen therapy
outputs:
  - name: orai_score
    type: integer
    description: Total ORAI score (sum of age, weight, and estrogen components)
  - name: recommendation
    type: string
    description: Clinical recommendation based on the score
---

# Osteoporosis Risk Assessment Instrument (ORAI)

## Description
The ORAI is a validated clinical decision tool that identifies postmenopausal women at risk for osteoporosis and determines whether bone densitometry (DXA) screening is warranted. It uses three simple clinical variables: age, weight, and current estrogen use.

## Clinical Use Case
- Use for women aged 45 years and older
- Specifically designed for postmenopausal women
- Not recommended for patients at risk of secondary osteoporosis
- Helps determine whether to refer for bone densitometry screening

## Calculation Steps

### Step 1: Age Score
| Age Range | Points |
|-----------|--------|
| 45–54     | 0      |
| 55–64     | 5      |
| 65–74     | 9      |
| ≥75       | 15     |

### Step 2: Weight Score
| Weight (kg)     | Points |
|-----------------|--------|
| >69             | 0      |
| 60–69           | 3      |
| <60             | 9      |

### Step 3: Estrogen Use Score
| Current Estrogen Use | Points |
|----------------------|--------|
| Yes                  | 0      |
| No                   | 2      |

### Step 4: Total ORAI Score
Sum the points from all three categories.

## Interpretation
- **Score ≥ 9**: High risk for osteoporosis; bone densitometry (DXA) screening is recommended
- **Score < 9**: Lower risk profile; clinical judgment should guide further assessment

The ORAI has demonstrated sensitivity of approximately 93% for identifying osteoporosis in postmenopausal women.

## How to Run
bash
python "Osteoporosis Risk Assessment Instrument (ORAI)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Cadarette SM, et al. Development and validation of the Osteoporosis Risk Assessment Instrument to facilitate selection of women for bone densitometry. CMAJ. 2000;162(9):1289-1294.
- MDCalc: https://www.mdcalc.com/calc/10541/osteoporosis-risk-assessment-instrument-orai