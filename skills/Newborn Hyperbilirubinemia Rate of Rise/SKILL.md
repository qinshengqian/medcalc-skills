---
name: Newborn Hyperbilirubinemia Rate of Rise
description: Calculate rate of serum bilirubin rise between two TSB values to determine risk of severe hyperbilirubinemia in newborns
inputs:
  - name: bilirubin_1
    type: float
    description: First total serum bilirubin value in mg/dL
  - name: bilirubin_2
    type: float
    description: Second total serum bilirubin value in mg/dL (must be later than bilirubin_1)
  - name: time_interval_hours
    type: float
    description: Time interval between the two bilirubin measurements in hours
outputs:
  - name: rate_of_rise
    type: float
    description: Rate of TSB rise in mg/dL/hour
  - name: risk_category
    type: string
    description: Risk classification based on rate of rise (concerning if >0.2 mg/dL/hour, highly concerning if >0.5 mg/dL/hour)
---

# Newborn Hyperbilirubinemia Rate of Rise

## Description
This calculator computes the rate of rise of total serum bilirubin (TSB) between two serial measurements in newborns. A rapid rate of rise is a risk factor for severe hyperbilirubinemia and may indicate hemolytic disease or other pathological processes requiring urgent intervention.

## Clinical Use Case
Used when a newborn has two or more serial total serum bilirubin measurements and the clinician needs to assess whether the rate of increase is concerning. This is particularly relevant for:
- Infants with visible jaundice in the first 24-48 hours of life
- Infants with risk factors for hemolytic disease (ABO incompatibility, G6PD deficiency, etc.)
- Infants whose bilirubin is approaching phototherapy thresholds
- Determining urgency of intervention (phototherapy, exchange transfusion)

## Calculation Steps
1. Identify two serial total serum bilirubin (TSB) values from the laboratory results
2. Determine the time interval between the two measurements in hours
3. Calculate the rate of rise: Rate = (Bilirubin #2 - Bilirubin #1) / Time Interval (hours)
4. Classify risk based on the rate:
   - ≤ 0.2 mg/dL/hour: Within acceptable limits (not a risk factor)
   - > 0.2 mg/dL/hour: Concerning rate of rise (risk factor for severe hyperbilirubinemia per AAP guidelines)
   - > 0.5 mg/dL/hour: Highly concerning (may indicate brisk hemolysis; warrants urgent evaluation and intervention)

## Interpretation
- **Rate ≤ 0.2 mg/dL/hour (≤ 3.4 µmol/L/hour)**: Not a risk factor for severe hyperbilirubinemia. Continue routine monitoring.
- **Rate > 0.2 mg/dL/hour (> 3.4 µmol/L/hour)**: A risk factor for severe hyperbilirubinemia per AAP guidelines. Consider:
  - Initiating or intensifying phototherapy
  - Evaluating for hemolytic disease (blood type, DAT, CBC, reticulocyte count)
  - More frequent bilirubin monitoring
- **Rate > 0.5 mg/dL/hour**: Highly concerning for brisk hemolysis. Consider:
  - Urgent intensive phototherapy
  - Immediate workup for hemolytic etiology
  - Preparation for possible exchange transfusion if approaching threshold

### Additional Context
After the first 24 hours, a rate of rise > 0.2 mg/dL/hour is considered a risk factor. In the first 24 hours, a rate > 0.3 mg/dL/hour is concerning. A rise of > 5 mg/dL/day is also considered pathological.

## References
1. AAP Subcommittee on Hyperbilirubinemia. Clinical Practice Guideline: Management of Hyperbilirubinemia in the Newborn Infant 35 or More Weeks of Gestation. Pediatrics, vol. 114, no. 1, 2004, pp. 297-316.
2. Barrington KJ, Sankaran K. Guidelines for Detection, Management and Prevention of Hyperbilirubinemia in Term and Late Preterm Newborn Infants. Paediatrics & Child Health, vol. 12, no. suppl_B, 2007.
3. Merck Manual Professional: Neonatal Hyperbilirubinemia - Rate of rise > 0.2 mg/dL/hour or > 5 mg/dL/day.
4. UIHC Stead Family Children's Hospital: Jaundice NICU Handbook - Rise > 0.5 mg/dL/hour may indicate brisk hemolysis.

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>

The script will automatically query the EHR database for serial bilirubin measurements, calculate the rate of rise, and classify the risk category.