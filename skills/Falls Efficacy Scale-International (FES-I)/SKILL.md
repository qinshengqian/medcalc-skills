---
name: Falls Efficacy Scale-International (FES-I)
description: A 16-item questionnaire assessing concern about falling across physical and social activities in older adults, with total score ranging from 16 (no concern) to 64 (severe concern).
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: fes_i_total_score
    type: integer
    description: Total FES-I score (16-64)
  - name: concern_level
    type: string
    description: Level of concern about falling (Low/Moderate/High)
  - name: item_scores
    type: object
    description: Individual item scores for each of the 16 FES-I activities
---

# Falls Efficacy Scale-International (FES-I)

## Description
The FES-I is a 16-item questionnaire developed by the Prevention of Falls Network Europe (ProFaNE) project to assess concern about falling during a range of physical and social activities. Each item is scored on a 4-point Likert scale: 1 = Not at all concerned, 2 = Somewhat concerned, 3 = Fairly concerned, 4 = Very concerned. The total score ranges from 16 to 64, with higher scores indicating greater concern about falling.

## Clinical Use Case
The FES-I is used in older adults and individuals at increased risk of falls to:
- Quantify fear/concern about falling across daily activities
- Identify activities where concern is highest
- Determine if fear of falling is disproportionate to physical ability
- Monitor changes in fall-related concern over time
- Guide targeted interventions for fall prevention

## Calculation Steps
1. Query the EHR database for patient demographics, diagnoses, functional status, and clinical assessments.
2. Review clinical context including: near-falls history, transfer difficulty, balance test results (BBS, TUG), frailty level, comorbidities, living situation.
3. Assign item scores (1-4) for each of the 16 FES-I activities based on:
   - Documented functional abilities and limitations
   - Balance and mobility assessment findings
   - Observed apprehension during clinical encounter
   - Reported difficulty with ADLs/IADLs
   - Environmental and social context
4. Sum all 16 item scores to calculate the total FES-I score.
5. Classify concern level using validated cut-points.

### FES-I Items
1. Cleaning the house (e.g. sweep, vacuum, dust)
2. Getting dressed or undressed
3. Preparing simple meals
4. Taking a bath or shower
5. Going to the shop
6. Getting in or out of a chair
7. Going up or down stairs
8. Walking around in the neighborhood
9. Reaching for something above your head or on the ground
10. Going to answer the telephone before it stops ringing
11. Walking on a slippery surface (e.g. wet or icy)
12. Visiting a friend or relative
13. Walking in a place with crowds
14. Walking on an uneven surface (e.g. rocky ground, poorly maintained pavement)
15. Walking up or down a slope
16. Going out to a social event (e.g. religious service, family gathering, or club meeting)

### Scoring
- Each item: 1 (Not at all concerned) to 4 (Very concerned)
- Total score: Sum of all 16 items (range 16-64)

### Interpretation (Delbaere et al., 2010)
| Score Range | Concern Level |
|-------------|---------------|
| 16-19 | Low concern about falling |
| 20-27 | Moderate concern about falling |
| 28-64 | High concern about falling |

## Interpretation
- **Low concern (16-19):** Minimal worry about falls; generally consistent with good functional mobility.
- **Moderate concern (20-27):** Noticeable worry about falling during some activities; may indicate early activity avoidance.
- **High concern (28-64):** Significant fear of falling; likely contributing to activity restriction, deconditioning, and increased fall risk. The degree of concern should be compared to objective physical measures to determine if fear is disproportionate.

## References
1. Yardley L, Beyer N, Hauer K, et al. Development and initial validation of the Falls Efficacy Scale-International (FES-I). Age and Ageing. 2005;34(6):614-619.
2. Kempen GIJM, Yardley L, van Haastregt JCM, et al. The Short FES-I: a shortened version of the falls efficacy scale-international to assess fear of falling. Age and Ageing. 2008;37(1):45-50.
3. Delbaere K, Close JCT, Mikolaizak AS, et al. The Falls Efficacy Scale International (FES-I). A comprehensive longitudinal validation study. Age and Ageing. 2010;39(2):210-216.

## How to Run
bash
python "Falls Efficacy Scale-International (FES-I)/scripts/main.py" --patient_id <PATIENT_ID>
