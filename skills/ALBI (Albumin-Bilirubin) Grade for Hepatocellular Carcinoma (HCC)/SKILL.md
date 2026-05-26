---
name: ALBI (Albumin-Bilirubin) Grade for Hepatocellular Carcinoma (HCC)
description: Calculates the ALBI score and grade based on serum albumin and total bilirubin to assess liver function in HCC patients.
inputs:
  - name: albumin
    type: float
    description: Serum albumin level in g/dL
  - name: bilirubin
    type: float
    description: Serum total bilirubin level in mg/dL
outputs:
  - name: albi_score
    type: float
    description: The calculated ALBI score
  - name: albi_grade
    type: integer
    description: ALBI grade (1, 2, or 3) indicating liver function severity
---

# ALBI (Albumin-Bilirubin) Grade for Hepatocellular Carcinoma (HCC)

## Description
The ALBI (Albumin-Bilirubin) grade is a simple, evidence-based scoring system that uses only serum albumin and total bilirubin to assess liver function in patients with hepatocellular carcinoma (HCC). It was developed as an alternative to the Child-Pugh score, offering objectivity and simplicity without relying on subjective assessments like ascites or encephalopathy.

## Clinical Use Case
- Assessing hepatic reserve in HCC patients to guide treatment decisions
- Stratifying patients for prognosis across BCLC stages
- Determining eligibility for curative therapies (resection, transplant)
- Comparing liver function across clinical trials

## Calculation Steps
1. Obtain serum albumin (g/dL) and total bilirubin (mg/dL)
2. Convert units:
   - Albumin: g/dL × 10 = g/L
   - Bilirubin: mg/dL × 17.1 = µmol/L
3. Calculate ALBI score:
   ALBI = (log10[total bilirubin µmol/L] × 0.66) + (albumin g/L × -0.085)
4. Determine ALBI Grade:
   - Grade 1: ALBI score ≤ -2.60 (best liver function)
   - Grade 2: ALBI score > -2.60 and ≤ -1.39 (moderate liver function)
   - Grade 3: ALBI score > -1.39 (worst liver function / severe liver dysfunction)

## Interpretation
- **ALBI Grade 1**: Preserved liver function; patient is typically a good candidate for curative therapies including resection and transplant
- **ALBI Grade 2**: Moderate liver dysfunction; treatment options may be more limited; transplant listing may be preferred over resection
- **ALBI Grade 3**: Severe liver dysfunction; generally only palliative options; poor prognosis

## References
- Johnson PJ, Berhane S, Kagebayashi C, et al. Assessment of liver function in patients with hepatocellular carcinoma: a new evidence-based approach—the ALBI grade. J Clin Oncol. 2015;33(6):550-558.
- Hiraoka A, Kumada T, Michitaka K, et al. Usefulness of the ALBI grade for evaluating liver function in HCC patients.

## How to Run
bash
python "ALBI (Albumin-Bilirubin) Grade for Hepatocellular Carcinoma (HCC)/scripts/main.py" --patient_id <PATIENT_ID>
