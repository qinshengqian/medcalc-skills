---
name: Child-Pugh Score for Cirrhosis Mortality
description: Calculates the Child-Pugh score to assess prognosis and mortality risk in patients with cirrhosis, based on bilirubin, albumin, INR, ascites, and hepatic encephalopathy.
inputs:
  - name: total_bilirubin_mg_dL
    type: float
    description: Total bilirubin in mg/dL
  - name: albumin_g_dL
    type: float
    description: Serum albumin in g/dL
  - name: inr
    type: float
    description: International Normalized Ratio
  - name: ascites
    type: string
    description: Ascites status - 'none', 'slight', or 'moderate_severe'
  - name: encephalopathy
    type: string
    description: Hepatic encephalopathy grade - 'none', 'grade1_2', or 'grade3_4'
outputs:
  - name: total_score
    type: integer
    description: Total Child-Pugh score (5-15)
  - name: class
    type: string
    description: Child-Pugh class (A, B, or C)
---

# Child-Pugh Score for Cirrhosis Mortality

## Description
The Child-Pugh score is a validated clinical scoring system used to assess the prognosis and mortality risk in patients with cirrhosis of the liver. It is also used to guide treatment decisions, including dosing of hepatotoxic medications and assessment of surgical candidacy.

## Clinical Use Case
This calculator is used when a patient presents with liver dysfunction (e.g., elevated bilirubin, low albumin, coagulopathy) and the clinician needs to:
- Determine the severity of liver disease
- Guide antimicrobial dosing (especially for agents cleared hepatically)
- Assess prognosis for patients with hepatic involvement
- Determine eligibility for procedures or transplants

## Calculation Steps
The Child-Pugh score is calculated by summing 5 parameters, each scored 1-3 points:

### 1. Total Bilirubin (mg/dL)
- < 2 mg/dL -> 1 point
- 2-3 mg/dL -> 2 points
- > 3 mg/dL -> 3 points

### 2. Serum Albumin (g/dL)
- > 3.5 g/dL -> 1 point
- 2.8-3.5 g/dL -> 2 points
- < 2.8 g/dL -> 3 points

### 3. INR
- < 1.3 -> 1 point
- 1.3-1.5 -> 2 points
- > 1.5 -> 3 points

### 4. Ascites
- None -> 1 point
- Slight -> 2 points
- Moderate/Severe -> 3 points

### 5. Hepatic Encephalopathy
- None -> 1 point
- Grade 1-2 -> 2 points
- Grade 3-4 -> 3 points

## Interpretation

| Score | Class | 1-Year Survival | 2-Year Survival |
|-------|-------|-----------------|-----------------|
| 5-6   | A     | ~100%           | ~85%            |
| 7-9   | B     | ~80%            | ~45%            |
| 10-15 | C     | ~45%            | ~10%            |

## References
- Child CG, Turcotte JG, et al. Surgery and portal hypertension. Major Problems in Clinical Surgery. 1964.
- Pugh RN, Murray-Lyon IM, et al. Transection of the oesophagus for bleeding oesophageal varices. Br J Surg. 1973;60(8):646-649.

## How to Run
```bash
python "Child-Pugh Score for Cirrhosis Mortality/scripts/main.py" --patient_id <PATIENT_ID>
```
