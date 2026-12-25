---
name: Benzodiazepine Conversion Calculator
description: Converts doses between benzodiazepines (oral and IV) using standardized equivalency ratios referenced to 10 mg diazepam as the standard unit, with PO-to-IV bioavailability adjustments and incomplete cross-tolerance dosing guidance.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to query the EHR for current benzodiazepine orders and dosing history.
outputs:
  - name: source_benzodiazepine
    type: string
    description: The name of the benzodiazepine being converted from.
  - name: source_dose_mg
    type: float
    description: The total daily dose (mg) of the source benzodiazepine.
  - name: target_benzodiazepine
    type: string
    description: The name of the benzodiazepine being converted to.
  - name: target_dose_mg
    type: float
    description: The equivalent total daily dose (mg) of the target benzodiazepine.
  - name: conversion_ratio
    type: float
    description: The equivalency ratio used (mg source per 10 mg diazepam equivalent).
---

# Benzodiazepine Conversion Calculator

## Description
This calculator provides approximate dose equivalents between different benzodiazepines across oral and IV routes, using 10 mg of oral diazepam as the standard reference unit. It includes PO-to-IV bioavailability adjustments and incomplete cross-tolerance dose reduction guidance. It is designed to assist clinicians in converting benzodiazepine doses when switching between agents or routes (e.g., from PO chlordiazepoxide to IV lorazepam for alcohol withdrawal management in intubated ICU patients).

## Clinical Use Case
- Converting benzodiazepine doses when transitioning between agents (e.g., chlordiazepoxide → diazepam for IV titration in intubated patients)
- Converting from PO to IV route when enteral absorption is unreliable (e.g., critical illness, gut edema)
- Calculating total benzodiazepine burden across multiple agents
- Guiding dose adjustments in patients with prior benzodiazepine exposure (e.g., ED administration before ICU transfer)

## Calculation Steps
1. Query the EHR for the patient's current and recent benzodiazepine orders, including drug name, dose, frequency, and route.
2. Calculate the total daily dose (mg) of the source benzodiazepine.
3. If converting PO → IV, adjust for bioavailability:
   - Diazepam PO bioavailability: ~95%
   - Lorazepam PO bioavailability: ~90%
   - Midazolam PO bioavailability: ~40% (significant first-pass metabolism)
4. Apply the standardized equivalency ratio referenced to 10 mg diazepam:
   - ChlordiazePOXIDE: 100 mg ≈ 10 mg diazepam
   - ALPRAZolam: 1 mg ≈ 10 mg diazepam
   - ClonazePAM: 0.5 mg ≈ 10 mg diazepam
   - LORazepam: 2 mg ≈ 10 mg diazepam
   - Midazolam (IV): 5 mg ≈ 10 mg diazepam
   - Oxazepam: 30 mg ≈ 10 mg diazepam
   - Temazepam: 20 mg ≈ 10 mg diazepam
   - Triazolam: 0.5 mg ≈ 10 mg diazepam
5. Convert the source dose to diazepam equivalents, then to the target benzodiazepine.
6. Apply 25-50% dose reduction for incomplete cross-tolerance when switching between different benzodiazepines.
7. Report the equivalent dose as a range (full equivalent, 25% reduced, 50% reduced).

## Interpretation
- These conversions are **estimates only**. Individual patient factors (tolerance, age, hepatic function, concurrent medications) significantly affect actual equivalency.
- Do not use to calculate initial doses for benzodiazepine-naïve patients.
- Always titrate to clinical response rather than relying solely on calculated equivalents.
- When switching between different benzodiazepines, reduce the calculated equivalent by 25-50% to account for incomplete cross-tolerance and avoid over-sedation, then titrate up as needed.
- Abrupt discontinuation should be avoided as it can precipitate withdrawal, including seizures.

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>


## References
- MDCalc Benzodiazepine Conversion Calculator (Hayes BD, Koehl JL)
- ASAM Benzodiazepine Dose Equivalents Guidelines (2025)
- ClinCalc Benzodiazepine Equivalents Conversion Calculator
- Barr J, et al. Clinical Practice Guidelines for the Management of Pain, Agitation, and Delirium in Adult Patients in the ICU. Crit Care Med 2013.