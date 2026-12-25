---
name: Barthel Index for Activities of Daily Living (ADL)
description: Assesses functional independence in 10 activities of daily living, producing a score from 0 (fully dependent) to 100 (fully independent).
inputs:
  - name: feeding
    type: integer
    description: Ability to feed self (0=dependent, 5=needs help, 10=independent)
  - name: grooming
    type: integer
    description: Ability to groom face/hair/teeth/shave (0=needs help, 5=independent)
  - name: bathing
    type: integer
    description: Ability to bathe self (0=dependent, 5=independent)
  - name: dressing
    type: integer
    description: Ability to dress self (0=dependent, 5=needs help, 10=independent)
  - name: bowels
    type: integer
    description: Bowel continence (0=incontinent, 5=occasional accident, 10=continent)
  - name: bladder
    type: integer
    description: Bladder continence (0=incontinent, 5=occasional accident, 10=continent)
  - name: toilet_use
    type: integer
    description: Ability to use toilet (0=dependent, 5=needs help, 10=independent)
  - name: transfers
    type: integer
    description: Ability to transfer between bed and chair (0=dependent, 5=major help, 10=minor help, 15=independent)
  - name: mobility
    type: integer
    description: Ability to walk or propel wheelchair (0=immobile, 5=independent in wheelchair, 10=walks with help, 15=independent walker 50+ yards)
  - name: stairs
    type: integer
    description: Ability to climb stairs (0=unable, 5=needs help, 10=independent)
outputs:
  - name: barthel_score
    type: integer
    description: Total Barthel Index score (0-100)
  - name: independence_level
    type: string
    description: Classification of functional dependence level
---

# Barthel Index for Activities of Daily Living (ADL)

## Description
The Barthel Index measures performance in 10 activities of daily living (ADLs), providing a total score from 0 to 100. Higher scores indicate greater independence. It is widely used in rehabilitation and oncology settings to establish baseline functional status and monitor changes over time.

## Clinical Use Case
- Establishing baseline functional independence before oncologic treatment
- Determining eligibility for aggressive vs. palliative therapy
- Planning rehabilitation and discharge needs
- Serial monitoring of functional decline or improvement

## Calculation Steps
1. Score each of the 10 ADL domains based on the patient's observed or reported level of independence:
   - **Feeding** (0, 5, 10): 10=Independent; 5=Needs help cutting/spreading; 0=Dependent
   - **Grooming** (0, 5): 5=Independent face/hair/teeth/shaving; 0=Needs help
   - **Bathing** (0, 5): 5=Independent; 0=Dependent
   - **Dressing** (0, 5, 10): 10=Independent; 5=Needs help but can do half; 0=Dependent
   - **Bowels** (0, 5, 10): 10=Continent; 5=Occasional accident; 0=Incontinent
   - **Bladder** (0, 5, 10): 10=Continent; 5=Occasional accident (≤1/week); 0=Incontinent
   - **Toilet Use** (0, 5, 10): 10=Independent; 5=Needs some help; 0=Dependent
   - **Transfers** (0, 5, 10, 15): 15=Independent; 10=Minor help; 5=Major help; 0=Dependent
   - **Mobility** (0, 5, 10, 15): 15=Walks 50+ yards independently; 10=Walks with help; 5=Wheelchair independent; 0=Immobile
   - **Stairs** (0, 5, 10): 10=Independent; 5=Needs help; 0=Unable
2. Sum all domain scores to obtain the total Barthel Index score (0-100).

## Interpretation
| Score Range | Independence Level |
|-------------|-------------------|
| 100 | Fully independent |
| 91-99 | Slight dependence |
| 61-90 | Moderate dependence |
| 21-60 | Severe dependence |
| 0-20 | Total dependence |

## References
- Mahoney FI, Barthel DW. Functional evaluation: the Barthel Index. Md State Med J. 1965;14:61-65.
- Wade DT, Collin C. The Barthel ADL Index: a standard measure of physical disability? Int Disabil Stud. 1988;10(2):64-67.

## How to Run
bash
python "Barthel Index for Activities of Daily Living (ADL)/scripts/main.py" --patient_id <PATIENT_ID>
