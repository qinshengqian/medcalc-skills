---
name: Truelove and Witts Severity Index for Ulcerative Colitis
description: Classifies the severity of ulcerative colitis flares as mild, moderate, or severe based on the Truelove and Witts criteria (stool frequency, visible blood, temperature, pulse, hemoglobin, and ESR).
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to query EHR data
outputs:
  - name: severity_classification
    type: string
    description: The severity classification (Mild, Moderate, or Severe)
  - name: criteria_met
    type: object
    description: Detailed breakdown of which severe criteria are met
---

# Truelove and Witts Severity Index for Ulcerative Colitis

## Description
The Truelove and Witts Severity Index is the classic and widely used classification system for assessing the severity of acute ulcerative colitis flares. It categorizes disease activity into mild, moderate, or severe based on six clinical and laboratory criteria.

## Clinical Use Case
This index is used at the time of admission for patients presenting with an acute flare of ulcerative colitis to determine the urgency and intensity of treatment. Patients classified as severe require inpatient management with intravenous corticosteroids and may need escalation to rescue therapy (cyclosporine, infliximab, or colectomy) if no improvement within 3-5 days.

## Calculation Steps
The Truelove and Witts criteria for **Severe** UC require ALL of the following:
1. **Stool frequency**: >6 stools per day
2. **Visible blood**: Blood in ≥50% of stools (macroscopic blood)
3. **Temperature**: >37.5°C
4. **Pulse**: >90 bpm
5. **Hemoglobin**: <10.5 g/dL
6. **ESR**: >30 mm/hr

**Mild** UC requires ALL of the following:
1. **Stool frequency**: <4 stools per day
2. **Visible blood**: None or trace only
3. **Temperature**: Normal
4. **Pulse**: Normal
5. **Hemoglobin**: Normal
6. **ESR**: <20 mm/hr

**Moderate** UC falls between mild and severe.

### Classification Logic
- If all 6 severe criteria are met → **Severe**
- If all 6 mild criteria are met → **Mild**
- Otherwise → **Moderate**

In practice, any patient meeting severe criteria warrants aggressive inpatient management.

## Interpretation
- **Severe**: Requires inpatient admission with IV corticosteroids. If no improvement in 3-5 days, consider rescue therapy (cyclosporine, infliximab) or surgical consultation for colectomy.
- **Moderate**: May require hospitalization; usually treated with oral or IV steroids depending on clinical status.
- **Mild**: Typically managed outpatient with oral 5-ASAs and/or topical therapy.

## References
- Truelove SC, Witts LJ. Cortisone in ulcerative colitis; final report on a therapeutic trial. Br Med J. 1955;2(4947):1041-1048.
- Turner D, et al. Colectomy rates for ulcerative colitis have fallen: a meta-analysis. Am J Gastroenterol. 2007;102(7):1449-1458.

## How to Run

python "Truelove and Witts Severity Index for Ulcerative Colitis/scripts/main.py" --patient_id <PATIENT_ID>
