---
name: Mayo Early Screen for Discharge Planning
description: Identifies patients early in their hospital stay who may need specialized discharge planning services based on age, disability, living status, and walking limitation.
inputs:
  - name: age
    type: integer
    description: Patient age in years
  - name: rankin_score
    type: integer
    description: Modified Rankin Disability Scale score (0-5)
  - name: lives_alone
    type: boolean
    description: Whether the patient lives alone prior to admission
  - name: walking_limitation
    type: boolean
    description: Whether the patient has self-reported walking limitation (uses assistive device or limited walking distance)
outputs:
  - name: esdp_total_score
    type: integer
    description: Total ESDP score (range 0-10)
  - name: referral_needed
    type: boolean
    description: Whether the patient should be referred for specialized discharge planning (score >= 10)
---

# Mayo Early Screen for Discharge Planning

## Description
The Early Screen for Discharge Planning (ESDP) was developed at Mayo Clinic to identify patients early in their hospital stay who may need specialized discharge planning services. It is a concise 4-item screening tool that incorporates age, Rankin disability score, prior living status, and self-reported walking limitation. The logistic regression model indicated that the odds of using discharge planning services increased by 22% for every one unit increase in the screening score.

## Clinical Use Case
Use this tool early in a patient's hospitalization to determine whether they should be referred for specialized discharge planning services. It is particularly useful for older adults, patients with functional limitations, those living alone, and patients with mobility impairments who may require complex discharge arrangements.

## Calculation Steps

### Step 1: Age Score
| Age Range | Points |
|-----------|--------|
| < 60      | 0      |
| 60-69     | 1      |
| 70-79     | 2      |
| ≥ 80      | 3      |

### Step 2: Rankin Disability Scale Score
| Rankin Score | Description                      | Points |
|--------------|----------------------------------|--------|
| 0-1          | No symptoms / no significant disability | 0      |
| 2            | Slight disability                | 1      |
| 3            | Moderate disability              | 2      |
| 4            | Moderately severe disability     | 3      |
| 5            | Severe disability                | 4      |

### Step 3: Prior Living Status
| Living Status  | Points |
|----------------|--------|
| Not alone      | 0      |
| Lives alone    | 1      |

### Step 4: Self-reported Walking Limitation
| Walking Status                         | Points |
|----------------------------------------|--------|
| No limitation                          | 0      |
| Uses assistive device or limited distance | 2    |

### Step 5: Sum All Points
Total ESDP Score = Age Points + Rankin Points + Living Status Points + Walking Limitation Points

## Interpretation
| Total Score | Recommendation                                    |
|-------------|---------------------------------------------------|
| ≥ 10        | Refer for specialized discharge planning services |
| < 10        | Routine discharge planning sufficient              |

## How to Run
bash
python "Mayo Early Screen for Discharge Planning/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Holland DE, Harris MR, Leibson CL, Pankratz VS, Krichbaum KE. Development and validation of a screen for specialized discharge planning services. Nursing Research. 2006;55(1):62-71.
2. Holland DE, Harris MR, Leibson CL, Pankratz VS, Krichbaum KE. Development and validation of a screen for specialized discharge planning services. Nursing Research. 2006 Jan-Feb;55(1):62-71.