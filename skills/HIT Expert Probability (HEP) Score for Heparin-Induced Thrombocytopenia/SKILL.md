---
name: HIT Expert Probability (HEP) Score for Heparin-Induced Thrombocytopenia
description: Pre-test clinical scoring model for HIT based on broad expert opinion, incorporating thrombocytopenia features and other causes of thrombocytopenia.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to retrieve data from the EHR database
outputs:
  - name: hep_score
    type: integer
    description: Total HEP Score (higher scores indicate greater probability of HIT)
  - name: probability_category
    type: string
    description: Pretest probability category based on the HEP score
---

# HIT Expert Probability (HEP) Score for Heparin-Induced Thrombocytopenia

## Description
The HIT Expert Probability (HEP) Score is a clinical scoring system developed to stratify the pre-test probability of heparin-induced thrombocytopenia (HIT). Unlike the 4Ts score, the HEP Score was derived from broad expert opinion and incorporates additional clinical features such as skin necrosis at heparin injection sites, acute systemic reactions, and detailed alternative causes of thrombocytopenia including severe DIC and indwelling devices.

## Clinical Use Case
The HEP Score is used when HIT is clinically suspected and a more detailed pre-test probability assessment is needed beyond the 4Ts score. It is particularly useful when:
- The 4Ts score indicates intermediate or high probability and further refinement is needed
- There are competing explanations for thrombocytopenia (e.g., sepsis, DIC) that need to be systematically weighed
- A decision about heparin discontinuation and switching to alternative anticoagulation must be made

## Calculation Steps

### Thrombocytopenia Features
1. **Type of HIT onset suspected**
   - Typical (5-10 days after heparin start): +2
   - Rapid (≤1 day if prior heparin exposure within 30 days): +3
   - Other/unclear: 0

2. **Magnitude of platelet count fall** (peak to nadir since heparin exposure)
   - <30%: -1
   - 30-50%: +1
   - >50%: +3

3. **Nadir platelet count**
   - ≤20 × 10⁹/L: -2
   - >20 × 10⁹/L: +2

4. **Skin necrosis at subcutaneous heparin injection sites**
   - No: 0
   - Yes: +3

5. **Acute systemic reaction after IV heparin bolus**
   - No: 0
   - Yes: +2

6. **Presence of bleeding, petechiae or extensive bruising**
   - No: 0
   - Yes: -1

### Other Causes of Thrombocytopenia
7. **Presence of chronic thrombocytopenic disorder**
   - No: 0
   - Yes: -1

8. **Newly initiated non-heparin medication known to cause thrombocytopenia**
   - No: 0
   - Yes: -1

9. **Severe infection**
   - No: 0
   - Yes: -2

10. **Severe DIC** (Fibrinogen <100 mg/dL AND D-dimer >5 μg/mL)
    - No: 0
    - Yes: -2

11. **Indwelling intra-arterial device** (IABP, VAD, ECMO)
    - No: 0
    - Yes: -2

12. **Cardiopulmonary bypass within previous 96 hours**
    - No: 0
    - Yes: -1

13. **No other apparent cause**
    - No: 0
    - Yes: +3

## Interpretation
- Score ≤0: Low probability — HIT unlikely; continue heparin with monitoring
- Score 1-2: Intermediate probability — consider further testing; clinical judgment required
- Score ≥3: High probability — strongly consider discontinuing heparin and initiating alternative anticoagulation pending laboratory confirmation

Note: The original HEP Score publication used a threshold of ≥3 points to suggest a high pre-test probability warranting heparin discontinuation and laboratory testing for HIT antibodies.

## References
1. Cuker A, Arepally G, Crowther MA, et al. The HIT Expert Probability (HEP) Score: a novel pre-test probability model for heparin-induced thrombocytopenia based on broad expert opinion. J Thromb Haemost. 2010;8(12):2642-2650.
2. Pishko AM, Fardin S, Lefaivre CA, et al. Prospective comparison of the HEP score and 4Ts score for the diagnosis of heparin-induced thrombocytopenia. Blood Adv. 2018;2(22):3155-3162.

## How to Run
bash
python "HIT Expert Probability (HEP) Score for Heparin-Induced Thrombocytopenia/scripts/main.py" --patient_id <PATIENT_ID>


## Implementation Notes
- When platelet count timestamps or baseline values are missing from lab data, the script parses clinical text from the admission record (e.g., "down from 245 x10^9/L") to extract baseline platelet and heparin exposure duration.
- D-dimer values are automatically converted to μg/mL for the severe DIC threshold comparison (D-dimer >5 μg/mL). Common unit conversions handled include ug/L FEU (÷1000), ng/mL (÷1000), mg/L (1:1).
- Fibrinogen is converted to mg/dL when reported in g/L (×100).
- Severe DIC requires BOTH fibrinogen <100 mg/dL AND D-dimer >5 μg/mL.
- "No other apparent cause" is assessed systematically: if any competing cause is present (sepsis, DIC, chronic thrombocytopenia, new drug, indwelling device, CPB), this criterion is No.
