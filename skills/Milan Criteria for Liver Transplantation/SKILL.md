---
name: Milan Criteria for Liver Transplantation
description: Evaluates whether a hepatocellular carcinoma (HCC) meets the Milan Criteria for liver transplantation eligibility based on tumor number, size, vascular invasion, and extrahepatic spread.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR system
outputs:
  - name: meets_milan_criteria
    type: boolean
    description: Whether the patient meets Milan Criteria for liver transplantation
  - name: tumor_count
    type: integer
    description: Number of HCC tumors identified
  - name: largest_tumor_size_cm
    type: float
    description: Size of the largest tumor in centimeters
  - name: macrovascular_invasion
    type: boolean
    description: Whether macrovascular invasion is present
  - name: extrahepatic_spread
    type: boolean
    description: Whether extrahepatic spread is present
  - name: interpretation
    type: string
    description: Clinical interpretation of Milan Criteria assessment
---

# Milan Criteria for Liver Transplantation

## Description
The Milan Criteria define the selection parameters for patients with hepatocellular carcinoma (HCC) who are candidates for orthotopic liver transplantation. Originally proposed by Mazzaferro et al. (1996), these criteria have become the international standard for HCC transplant eligibility.

## Clinical Use Case
Used when evaluating a patient with HCC for liver transplantation listing. The criteria help determine whether a patient's tumor burden falls within acceptable limits for transplantation, which is associated with 4-year survival rates exceeding 85% and recurrence-free survival exceeding 92%.

## Calculation Steps
1. Identify all HCC lesions from imaging (MRI/CT) reports
2. Count the total number of tumors
3. Measure the size of the largest tumor
4. Assess for macrovascular invasion (portal vein, hepatic vein involvement)
5. Assess for extrahepatic spread (metastases, lymph node involvement)
6. Apply the Milan Criteria:
   - **Meets criteria** if:
     - Single tumor ≤ 5 cm, OR
     - Up to 3 tumors, each ≤ 3 cm
     - AND no macrovascular invasion
     - AND no extrahepatic spread
   - **Does not meet criteria** if any of the above conditions are violated

## Interpretation
- **Meets Milan Criteria**: Patient is eligible for liver transplantation listing under standard criteria. Proceed with transplant evaluation.
- **Does not meet Milan Criteria**: Patient exceeds transplant thresholds. Consider:
  - Downstaging strategies (TACE, RFA, etc.) to bring tumor within criteria
  - Extended criteria (e.g., UCSF, Up-to-7) at selected transplant centers
  - Alternative non-transplant therapies

## References
- Mazzaferro V, et al. Liver transplantation for the treatment of small hepatocellular carcinomas in patients with cirrhosis. N Engl J Med. 1996;334(11):693-699.
- UNOS/OPTN policies for HCC exception points

## How to Run
bash
python "Milan Criteria for Liver Transplantation/scripts/main.py" --patient_id <PATIENT_ID>
