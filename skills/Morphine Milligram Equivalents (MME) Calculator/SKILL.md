---
name: Morphine Milligram Equivalents (MME) Calculator
description: Calculates total daily Morphine Milligram Equivalents (MME) from all active opioid orders for a patient, using CDC-recommended conversion factors.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to query the EHR database
outputs:
  - name: total_daily_mme
    type: float
    description: Total daily Morphine Milligram Equivalents
  - name: individual_mme_breakdown
    type: string
    description: Detailed breakdown of MME contribution from each opioid order
  - name: risk_level
    type: string
    description: Risk stratification based on total daily MME
---

# Morphine Milligram Equivalents (MME) Calculator

## Description
This calculator computes the total daily Morphine Milligram Equivalents (MME) for a patient by querying all active opioid medication orders from the EHR database, converting each opioid to its morphine-equivalent dose using CDC-recommended conversion factors, and summing them to provide a total daily MME.

## Clinical Use Case
Used when a clinician needs to understand a patient's total opioid burden in standardized morphine-equivalent terms. This is critical for:
- Assessing overdose risk (CDC guidelines: ≥50 MME/day increases risk; ≥90 MME/day is particularly dangerous)
- Planning opioid rotation or tapering strategies
- Evaluating appropriateness of opioid dosing before simplifying regimens
- Having informed conversations with patients about opioid safety

## Calculation Steps
1. Query the `order_inpatient` table for all active drug orders for the patient (drug_flag = 'Y' or '1')
2. Query the `examination_report` table for home opioid medications documented in medical_history
3. Identify opioid medications by pattern matching against known opioid drug names
4. For each inpatient opioid order:
   a. Extract the drug name, once_dose (mg), and frequency
   b. **For PCA orders**: Parse `special_execution_dose` for demand dose, lockout interval, and basal rate
      - Basal MME = basal rate (mg/h) × 24 × conversion factor
      - Max demand doses/day = 1440 / lockout (min)
      - Typical demand MME = demand dose × (50% of max demands) × conversion factor
      - Max demand MME = demand dose × max demands × conversion factor
   c. **For continuous infusions** (dose_unit = mg/h or frequency = Continuous): daily dose = hourly rate × 24
   d. For scheduled orders: Convert the frequency to a daily dosing count (e.g., q12h → 2, q6h → 4)
   e. Calculate the total daily dose in mg = once_dose × daily_frequency
   f. Apply the appropriate MME conversion factor to get MME/day
5. For home opioid medications, parse the medical_history text for opioid names, doses, routes, and frequencies (e.g., 'oxycodone 40 mg PO BID plus 10 mg PO QID')
6. For PRN orders, calculate both the maximum possible MME (all allowed doses) and typical estimated MME
7. Sum all individual MME values (inpatient + home) to get the total daily MME
8. Assign a risk level based on CDC thresholds

## MME Conversion Factors (CDC)
| Opioid | Route | MME Conversion Factor (1 mg = X mg oral morphine) |
|--------|-------|----------------------------------------------|
| Codeine | PO | 0.15 |
| Fentanyl transdermal | Transdermal | 12.6 per mcg/hr (special calculation: mcg/hr × 2.4) |
| Fentanyl IV | IV | 300.0 (1 mg IV fentanyl ≈ 100 mg IV morphine ≈ 300 mg oral morphine) |
| Hydrocodone | PO | 1.0 |
| Hydromorphone | PO | 4.0 |
| Hydromorphone | IV | 20.0 (1 mg IV hydromorphone ≈ 20 mg oral morphine) |
| Methadone | PO | 4–12 (dose-dependent) |
| Morphine | PO | 1.0 |
| Morphine | IV | 3.0 (1 mg IV morphine ≈ 3 mg oral morphine) |
| Oxycodone | PO | 1.5 |
| Oxymorphone | PO | 3.0 |
| Tapentadol | PO | 0.4 |
| Tramadol | PO | 0.1 |

## Frequency to Daily Dose Conversion
| Frequency | Doses per Day |
|-----------|---------------|
| QD / once daily / q24h | 1 |
| BID / q12h | 2 |
| TID / q8h | 3 |
| QID / q6h | 4 |
| q4h | 6 |

## Risk Level Interpretation (CDC Guidelines)
| Total Daily MME | Risk Level |
|------------------|------------|
| < 30 MME/day | Low risk |
| 30–49 MME/day | Moderate risk |
| 50–89 MME/day | High risk – carefully reassess |
| ≥ 90 MME/day | Very high risk – avoid or justify; consider specialist referral |

## How to Run
bash
python "Morphine Milligram Equivalents (MME) Calculator/scripts/main.py" --patient_id <PATIENT_ID>


## References
- CDC Guideline for Prescribing Opioids for Chronic Pain (2022)
- MME Conversion Factors: https://www.cdc.gov/opioids/basics/prescribing.html
