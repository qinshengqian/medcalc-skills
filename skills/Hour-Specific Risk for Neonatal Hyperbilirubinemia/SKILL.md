---
name: Hour-Specific Risk for Neonatal Hyperbilirubinemia
description: Classifies neonatal bilirubin levels into low, intermediate, or high-risk zones using the Bhutani nomogram and calculates the rate of bilirubin rise from serial measurements.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
  - name: total_serum_bilirubin
    type: float
    description: Most recent total serum bilirubin value in mg/dL
  - name: postnatal_age_hours
    type: integer
    description: Postnatal age in hours at the time of the bilirubin measurement
  - name: gestational_age_weeks
    type: integer
    description: Gestational age in weeks (used for AAP phototherapy threshold context)
outputs:
  - name: risk_zone
    type: string
    description: Risk zone classification (Low-risk, Intermediate-risk, or High-risk) per Bhutani nomogram
  - name: rate_of_rise
    type: float
    description: Rate of bilirubin rise in mg/dL/hour (if serial measurements available)
  - name: tsb_value
    type: float
    description: Current total serum bilirubin in mg/dL
  - name: postnatal_age_hours
    type: integer
    description: Postnatal age in hours at the time of the most recent measurement
---

# Hour-Specific Risk for Neonatal Hyperbilirubinemia

## Description
This calculator uses the Bhutani nomogram to classify a newborn's total serum bilirubin (TSB) level into a risk zone for developing significant hyperbilirubinemia, based on the infant's postnatal age in hours. It also calculates the rate of bilirubin rise from serial measurements to assist in kinetic assessment.

## Clinical Use Case
Use in otherwise healthy neonates ≥35 weeks gestational age at the time of discharge to assess risk for subsequent significant hyperbilirubinemia. Do not use in neonates with a positive direct Coombs test or those requiring phototherapy before 60 hours of age. Do not use to determine the need for exchange transfusion.

## Calculation Steps
1. **Retrieve Data**: Query the EHR for the patient's most recent total serum bilirubin (TSB) value, the postnatal age at measurement (hours), and any prior TSB measurements with timestamps.
2. **Classify Risk Zone**: Plot the TSB value against postnatal age on the Bhutani nomogram:
   - **Low-risk zone**: TSB below the 40th percentile threshold for age
   - **Intermediate-risk zone**: TSB between the 40th and 95th percentile thresholds
   - **High-risk zone**: TSB above the 95th percentile threshold
3. **Calculate Rate of Rise**: If two or more TSB measurements are available, compute the rate of rise as (TSB₂ - TSB₁) / (Age₂ - Age₁) in mg/dL/hour.
4. **Provide Clinical Context**: A rate of rise ≥0.5 mg/dL/hour may suggest hemolysis and warrants closer monitoring or additional workup.

### Bhutani Nomogram Thresholds (Key Hourly Boundaries)
| Age (hours) | Low-risk (<40th %ile) | Intermediate (40th–95th %ile) | High-risk (>95th %ile) |
|-------------|----------------------|-------------------------------|------------------------|
| 12          | <4.0                 | 4.0–7.5                       | >7.5                   |
| 18          | <5.0                 | 5.0–9.0                       | >9.0                   |
| 24          | <6.0                 | 6.0–10.5                      | >10.5                  |
| 30          | <7.0                 | 7.0–11.5                      | >11.5                  |
| 36          | <8.0                 | 8.0–13.0                      | >13.0                  |
| 42          | <8.5                 | 8.5–14.0                      | >14.0                  |
| 48          | <9.0                 | 9.0–14.5                      | >14.5                  |
| 60          | <10.0                | 10.0–15.5                     | >15.5                  |
| 72          | <10.5                | 10.5–16.0                     | >16.0                  |
| 84          | <11.0                | 11.0–16.5                     | >16.5                  |
| 96          | <11.5                | 11.5–17.0                     | >17.0                  |
| 108         | <12.0                | 12.0–17.5                     | >17.5                  |
| 120         | <12.5                | 12.5–18.0                     | >18.0                  |
| 144         | <13.0                | 13.0–18.5                     | >18.5                  |
| 168         | <13.5                | 13.5–19.0                     | >19.0                  |

Note: Thresholds between listed hours are interpolated linearly.

## Interpretation
- **Low-risk zone**: Very low risk of developing severe hyperbilirubinemia. Routine follow-up per AAP guidelines.
- **Intermediate-risk zone**: Moderate risk; close follow-up required. Consider clinical risk factors (breastfeeding, GA <38 weeks, sibling with jaundice requiring phototherapy, jaundice noted before discharge).
- **High-risk zone**: High probability of developing severe hyperbilirubinemia. Requires aggressive monitoring and likely intervention (phototherapy per AAP thresholds).
- **Rate of rise ≥0.5 mg/dL/hour**: Suggests possible hemolysis; warrants additional evaluation (Coombs test, CBC, blood type, reticulocyte count).

## How to Run
bash
# Using EHR database data:
python "Hour-Specific Risk for Neonatal Hyperbilirubinemia/scripts/main.py" --patient_id <PATIENT_ID>

# With manual overrides (when bilirubin data is not in the EHR):
python "Hour-Specific Risk for Neonatal Hyperbilirubinemia/scripts/main.py" --patient_id <PATIENT_ID> --tsb <TOTAL_SERUM_BILIRUBIN> --age_hours <POSTNATAL_AGE_HOURS> --ga_weeks <GESTATIONAL_AGE_WEEKS>


## References
1. Bhutani VK, Johnson L, Sivieri EM. Predictive ability of a predischarge hour-specific serum bilirubin for subsequent significant hyperbilirubinemia in healthy term and near-term newborns. Pediatrics. 1999;103(1):6-14.
2. AAP Subcommittee on Hyperbilirubinemia. Management of hyperbilirubinemia in the newborn infant 35 or more weeks of gestation. Pediatrics. 2004;114(1):297-316.
3. MDCalc: Hour-Specific Risk for Neonatal Hyperbilirubinemia. https://www.mdcalc.com/calc/10167/hour-specific-risk-neonatal-hyperbilirubinemia