---
name: Prognosis in Alcoholic Hepatitis
description: Estimates prognosis in alcoholic hepatitis using the MELD score
inputs:
  - name: creatinine
    type: float
    description: Serum creatinine in mg/dL (min 0.01, max 4.0 unless dialyzed)
  - name: bilirubin
    type: float
    description: Total serum bilirubin in mg/dL (min 0.01)
  - name: inr
    type: float
    description: International Normalized Ratio (INR, min 0.01)
outputs:
  - name: meld_score
    type: float
    description: MELD score (Model for End-Stage Liver Disease)
  - name: prognosis
    type: string
    description: Risk category based on MELD score for alcoholic hepatitis
---

# Prognosis in Alcoholic Hepatitis

## Description
This calculator estimates the prognosis in patients with alcoholic hepatitis using the Model for End-Stage Liver Disease (MELD) score. The MELD score was originally developed to predict mortality in patients undergoing transjugular intrahepatic portosystemic shunt (TIPS) procedures and was later validated as a predictor of short-term mortality in patients with end-stage liver disease awaiting transplantation. In the specific context of alcoholic hepatitis, the MELD score has been shown to accurately predict 90-day mortality and can guide treatment decisions, especially when the disease is complicated by ascites and/or encephalopathy.

## Clinical Use Case
- Assessing short-term prognosis in patients with alcoholic hepatitis
- Guiding treatment decisions (e.g., corticosteroid therapy, early transplant referral)
- Risk stratification for 90-day mortality
- Counseling patients and families regarding expected outcomes

## Calculation Steps
1. Obtain the patient's serum creatinine (mg/dL), total bilirubin (mg/dL), and INR.
2. Apply minimum floor values: creatinine ≥ 1.0 mg/dL, bilirubin ≥ 1.0 mg/dL, INR ≥ 1.0 (values below 1.0 are set to 1.0 for the formula).
3. If the patient has been dialyzed twice or more in the past week, set creatinine to 4.0 mg/dL.
4. Calculate the MELD score using the formula:
   MELD = 10 × [0.957 × ln(creatinine) + 0.378 × ln(bilirubin) + 1.120 × ln(INR) + 0.643]
5. Round the result to one decimal place.
6. Interpret the score:
   - MELD < 11: Low 90-day mortality risk (<10%)
   - MELD ≥ 11: Higher 90-day mortality risk (>10%)
   - MELD ≥ 20: Substantially elevated mortality risk
   - MELD ≥ 30: Very high mortality risk, consider urgent transplant evaluation

## Interpretation
- A MELD score of **29.9** indicates **very high 90-day mortality risk** in the context of alcoholic hepatitis.
- Patients with MELD ≥ 11 have significantly worse short-term outcomes and should be considered for aggressive management including corticosteroid therapy (if no contraindications) and early liver transplant evaluation.
- The MELD score complements other prognostic tools in alcoholic hepatitis, such as Maddrey's Discriminant Function and the Lille Model.

## References
1. Dunn W, Jamil LH, et al. MELD accurately predicts mortality in patients with alcoholic hepatitis. Hepatology. 2005;41(2):353-358.
2. Sheth M, et al. Utility of the Mayo End-Stage Liver Disease (MELD) score in assessing prognosis of patients with alcoholic hepatitis. BMC Gastroenterology. 2002;2:2.
3. Kamath PS, et al. A model to predict survival in patients with end-stage liver disease. Hepatology. 2001;33(2):464-470.

## How to Run
bash
python "Prognosis in Alcoholic Hepatitis/scripts/main.py" --patient_id <PATIENT_ID>
