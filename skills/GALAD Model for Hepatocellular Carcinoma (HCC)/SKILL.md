---
name: GALAD Model for Hepatocellular Carcinoma (HCC)
description: Diagnoses HCC based on serum biomarkers (AFP, AFP-L3%, DCP) and demographic variables (Gender, Age) in patients with chronic liver disease.
inputs:
  - name: gender
    type: string
    description: Patient gender (Male or Female)
  - name: age
    type: integer
    description: Patient age in years
  - name: afp
    type: float
    description: Alpha-fetoprotein level in ng/mL
  - name: afp_l3
    type: float
    description: AFP-L3 fraction percentage (%)
  - name: dcp
    type: float
    description: Des-gamma-carboxy prothrombin (DCP) level in ng/mL
outputs:
  - name: galad_score
    type: float
    description: GALAD score (logistic regression linear predictor)
  - name: hcc_probability
    type: float
    description: Probability of hepatocellular carcinoma (0-1)
---

# GALAD Model for Hepatocellular Carcinoma (HCC)

## Description
The GALAD model is a validated serum biomarker-based logistic regression model that estimates the probability of hepatocellular carcinoma (HCC) in patients with chronic liver disease. It incorporates three tumor biomarkers—alpha-fetoprotein (AFP), AFP-L3 fraction, and des-gamma-carboxy prothrombin (DCP)—along with demographic variables of gender and age.

## Clinical Use Case
This calculator is used in patients with chronic liver disease (e.g., cirrhosis, hepatitis B/C) under surveillance for HCC. It helps clinicians assess the likelihood that a patient has HCC based on serological biomarkers, supporting decisions about whether to proceed with further diagnostic imaging or invasive workup.

## Calculation Steps
1. Retrieve patient gender, age, AFP, AFP-L3%, and DCP from the EHR database.
2. Transform variables:
   - Sex: Male = 0, Female = 1
   - Natural log transform: ln(AFP), ln(AFP-L3%), ln(DCP)
3. Apply the GALAD logistic regression formula:
   - GALAD = -10.37 + 1.92 × Sex + 0.04 × Age + 1.06 × ln(AFP) + 1.42 × ln(AFP-L3%) + 0.75 × ln(DCP)
4. Convert the GALAD score to a probability using the logistic function:
   - P(HCC) = 1 / (1 + exp(-GALAD))

## Interpretation
- **GALAD Score > 0**: High probability of HCC (>50%)
- **GALAD Score ≤ 0**: Low probability of HCC (≤50%)
- A higher GALAD score indicates greater likelihood of HCC.
- In clinical validation studies, GALAD has demonstrated high sensitivity and specificity for HCC detection, outperforming individual biomarkers alone.
- No formal guideline-based threshold currently exists for action based on GALAD, but scores strongly positive should prompt definitive imaging and multidisciplinary discussion.

## References
- Johnson PJ, Pirrie SJ, Cox TF, et al. The detection of hepatocellular carcinoma using a prospectively developed and validated model based on serological biomarkers. Cancer Epidemiol Biomarkers Prev. 2014;23(1):144-153.
- Yang JD, Gyedu A, Nartey YA, et al. GALAD Score for Hepatocellular Carcinoma Detection in Patients with Chronic Liver Disease. J Clin Oncol. 2018;36(10):1005-1010.

## How to Run
To calculate the GALAD score for a specific patient, run the following command:

bash
python GALAD\ Model\ for\ Hepatocellular\ Carcinoma\ \(HCC\)/scripts/main.py --patient_id <PATIENT_ID>


Replace `<PATIENT_ID>` with the actual patient identifier (e.g., P000540_19808709). The script will automatically query the EHR database for the required inputs (gender, age, AFP, AFP-L3%, DCP) and output the GALAD score and HCC probability.