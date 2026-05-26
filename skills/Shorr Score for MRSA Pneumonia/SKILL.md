---
name: Shorr Score for MRSA Pneumonia
description: Identifies pneumonia patients at low risk for MRSA to guide empiric antibiotic selection.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database.
outputs:
  - name: shorr_score
    type: integer
    description: Total Shorr Score (0-10), where lower scores indicate lower MRSA risk.
  - name: risk_category
    type: string
    description: Risk category based on score (Low: 0-1, Intermediate: 2-5, High: 6+).
---

# Shorr Score for MRSA Pneumonia

## Description
The Shorr Score is a clinical prediction rule that stratifies patients presenting with pneumonia by their risk for methicillin-resistant *Staphylococcus aureus* (MRSA) infection. It was derived by Shorr et al. (2013) to help clinicians decide whether empiric anti-MRSA antibiotic coverage is warranted.

## Clinical Use Case
Use this score when a patient is admitted with pneumonia and you need to determine whether empiric MRSA coverage (e.g., vancomycin, linezolid) should be added to the antibiotic regimen. It is particularly useful in distinguishing patients who are at low risk for MRSA and can safely receive standard empiric therapy without anti-MRSA agents.

## Calculation Steps
The Shorr Score is calculated by summing the following points:

| Factor | Points |
|--------|--------|
| Age 19–29 or >79 years | +1 |
| Nursing home, skilled nursing facility, or long-term acute care exposure (within 90 days) | +1 |
| Prior IV antibiotic therapy (within 30 days) | +1 |
| Hospitalization for ≥2 days (within 90 days) | +2 |
| ICU admission (on or before index culture) | +2 |
| Any cerebrovascular disease (prior to admission) | +1 |
| Dementia | +1 |
| Female with diabetes mellitus | +1 |

**Maximum score: 10**

## Interpretation

| Score | Risk Category | MRSA Prevalence | Recommendation |
|-------|--------------|-----------------|----------------|
| 0–1 | Low | <10% | Routine antibiotic coverage; anti-MRSA therapy generally not needed |
| 2–5 | Intermediate | ~10–30% | Consider MRSA coverage based on clinical context and local epidemiology |
| ≥6 | High | >30% | Strongly consider empiric anti-MRSA coverage |

A score of 0–1 has a high negative predictive value (~89%) for MRSA, making it useful for ruling out MRSA in low-risk patients.

### Important Caveats
- Other risk factors for MRSA (infection with MRSA in the past year, known colonization, necrotizing or cavitary pneumonia, high severity-of-illness scores, preceding/concurrent influenza) should also be considered.
- Intended to guide the decision of MRSA treatment initiation; clinical judgment should determine continued treatment.

## How to Run
bash
python "Shorr Score for MRSA Pneumonia/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Shorr AF, Myers DE, Huang DB, Nathanson BH, Emons MF, Kollef MH. A risk score for identifying methicillin-resistant Staphylococcus aureus in patients presenting to the hospital with pneumonia. BMC Infect Dis. 2013;13:268. doi:10.1186/1471-2334-13-268
2. Shorr AF, Tabak YP, Killian AD, Gupta V, Liu LZ, Kollef MH. Healthcare-associated bloodstream infection: A distinct entity? Insights from a large US database. Crit Care Med. 2006;34(10):2588-2595.