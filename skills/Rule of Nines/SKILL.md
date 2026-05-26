---
name: Rule of Nines
description: Estimates total body surface area (TBSA) burned using the Rule of Nines, a standardized method for adult burn assessment.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to look up burn information from the EHR.
outputs:
  - name: tbsa_percentage
    type: float
    description: Estimated total body surface area percentage burned.
  - name: burn_breakdown
    type: string
    description: Detailed breakdown of TBSA by body region.
  - name: burn_severity
    type: string
    description: Classification of burn severity based on TBSA (minor, moderate, major/critical).
---

# Rule of Nines

## Description
The Rule of Nines is a standardized method for estimating the total body surface area (TBSA) affected by burns in adult patients. It assigns percentage values to major body regions, each divisible by 9, to provide a rapid clinical assessment.

## Clinical Use Case
Used in the initial assessment of burn patients to:
- Estimate fluid resuscitation requirements
- Determine severity classification
- Guide transfer decisions to burn centers
- Calculate Parkland formula fluid needs

## Calculation Steps

### Rule of Nines Body Region Percentages (Adults):
| Body Region | TBSA % |
|---|---|
| Head and neck | 9% |
| Anterior torso (chest + abdomen) | 18% |
| Posterior torso (back) | 18% |
| Each upper extremity | 9% |
| Each lower extremity | 18% |
| Perineum | 1% |

### Steps:
1. Identify all burn locations from the patient's physical examination and clinical documentation.
2. Map each burn location to the corresponding Rule of Nines body region.
3. Sum the percentages for all affected regions.
4. Classify burn severity based on TBSA and burn depth.

### Severity Classification (Partial-Thickness Burns):
- **Minor**: < 10% TBSA
- **Moderate**: 10-20% TBSA
- **Major/Critical**: > 20% TBSA (requires formal fluid resuscitation and burn center referral)

## Interpretation
- A TBSA > 20% for partial-thickness burns indicates a major burn requiring formal fluid resuscitation (e.g., Parkland formula).
- TBSA of 10-20% is moderate and may require IV fluid resuscitation depending on clinical context.
- TBSA < 10% is generally manageable with oral hydration and outpatient care.

## How to Run
bash
python "Rule of Nines/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Wallace AB. The exposure treatment of burns. Lancet. 1951;1(9):501-504.
- Advanced Trauma Life Support (ATLS) Student Course Manual, 10th Edition.
- American Burn Association. Guidelines for the Operation of Burn Centers.