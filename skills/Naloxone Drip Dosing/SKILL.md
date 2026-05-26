---
name: Naloxone Drip Dosing
description: Calculates naloxone continuous infusion rate for acute opioid overdose based on total bolus dose required in the first hour.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to query the EHR for naloxone administration data.
outputs:
  - name: total_bolus_dose_mg
    type: float
    description: Total naloxone bolus dose (mg) administered in the first hour to reverse respiratory depression.
  - name: recommended_infusion_rate_mg_per_hr
    type: float
    description: Recommended naloxone infusion rate (mg/hour), calculated as two-thirds of the total effective bolus dose.
  - name: titration_increment_mg_per_hr
    type: float
    description: Suggested titration increment (mg/hour), typically 0.04 mg/hr every 15 minutes based on clinical response.
---

# Naloxone Drip Dosing

## Description
Calculates the recommended naloxone continuous infusion rate for patients with respiratory or CNS depression from opioid overdose. The infusion rate is derived from the total naloxone bolus dose required to restore adequate ventilation in the first hour.

## Clinical Use Case
Use in ICU or ED settings for patients who have received naloxone boluses to reverse opioid-induced respiratory depression and require a continuous infusion to prevent re-sedation. Particularly relevant for patients with chronic opioid use who are at risk of both re-sedation (from long-acting opioids) and precipitated withdrawal (from excessive naloxone).

## Calculation Steps
1. **Determine total bolus dose**: Sum all naloxone IV push doses administered in the first hour to achieve adequate ventilatory drive. This is typically documented in the `special_execution_dose` field of the naloxone bolus order, or calculated from individual administered doses.
2. **Calculate infusion rate**: Multiply the total effective bolus dose by 2/3 to obtain the hourly infusion rate.
   - `Recommended Infusion Rate (mg/hr) = Total Bolus Dose (mg) × 2/3`
3. **Titration strategy**: Adjust the infusion rate in increments of 0.04 mg/hr every 15 minutes based on clinical response:
   - **Increase** if respiratory rate drops, sedation deepens, or oxygenation deteriorates.
   - **Decrease** if signs of withdrawal emerge (tachycardia, hypertension, agitation, diaphoresis).
4. **Weaning**: Once stable, reduce the infusion by 0.04 mg/hr every 1–2 hours while monitoring for recurrent sedation.

## Interpretation
- The 2/3 rule ensures that approximately two-thirds of the reversal effect is maintained per hour, preventing re-sedation from opioids with longer half-lives than naloxone (60–90 minutes).
- In chronic opioid users, use the minimum effective dose to avoid precipitating acute withdrawal.
- Monitor ventilatory parameters (RR, SpO2, EtCO2), sedation level (RASS/Pasero), and signs of withdrawal (COWS).
- Consider transitioning to buprenorphine-naloxone for opioid use disorder management once the patient is alert and airway-protected.

## References
- Goldfrank LR. Naloxone Drip Dosing. MD Calc. https://www.mdcalc.com/calc/4023/naloxone-drip-dosing
- Jordan MR, Morrison J. Naloxone. StatPearls. https://www.ncbi.nlm.nih.gov/books/NBK441910/
- EMCrit IBCC: Opioid Intoxication. https://emcrit.org/ibcc/opioid/
- CORE EM: Naloxone Masterclass. https://coreem.net/core/naloxone-masterclass/

## How to Run
bash
python Naloxone\ Drip\ Dosing/scripts/main.py --patient_id <PATIENT_ID>
