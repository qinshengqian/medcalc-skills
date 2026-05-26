---
name: Liver Decompensation Risk after Hepatectomy for Hepatocellular Carcinoma (HCC)
description: Predicts risk of liver decompensation after hepatectomy for hepatocellular carcinoma (HCC) based on portal hypertension status and extent of hepatectomy.
inputs:
  - name: portal_hypertension
    type: boolean
    description: "Portal hypertension defined as: at least F1 esophageal varices on endoscopy OR platelets <100,000/μL with splenomegaly (>12 cm diameter)"
  - name: major_hepatectomy
    type: boolean
    description: "Whether the planned hepatectomy is major (removal of ≥3 adjacent segments). Minor resection = <3 segments."
outputs:
  - name: risk_category
    type: string
    description: "Risk stratification for post-hepatectomy liver decompensation (High risk / Intermediate risk / Lower risk)"
---

# Liver Decompensation Risk after Hepatectomy for Hepatocellular Carcinoma (HCC)

## Description
This calculator predicts the risk of liver decompensation after hepatectomy for hepatocellular carcinoma (HCC). It uses two key clinical variables—portal hypertension status and the extent of planned hepatectomy—to stratify patients into risk categories for postoperative liver decompensation.

## Clinical Use Case
This tool is used when evaluating patients with HCC and chronic liver disease who are being considered for surgical resection. It helps clinicians:
- Weigh surgical versus non-surgical options for HCC
- Facilitate informed-consent discussions
- Determine whether resection is safe or whether transplant evaluation or locoregional therapy should be pursued instead

## Calculation Steps

### Step 1: Determine Portal Hypertension Status
Portal hypertension is present if EITHER criterion is met:
- At least F1 esophageal varices (small and straight) on endoscopy, OR
- Platelets < 100,000/μL WITH splenomegaly (>12 cm diameter on imaging)

### Step 2: Determine Hepatectomy Extent
- **Major resection**: Removal of ≥3 adjacent segments
- **Minor resection**: Removal of <3 segments

### Step 3: Determine Risk Category
Based on the combination of portal hypertension and hepatectomy extent:

| Portal Hypertension | Hepatectomy Extent | Risk Category |
|---------------------|-------------------|---------------|
| Yes | Major | **High risk** – Significant risk of postoperative liver decompensation; resection generally not recommended |
| Yes | Minor | **Intermediate risk** – Elevated risk; resection may be considered with caution; transplant evaluation preferred |
| No | Major | **Lower risk** – Resection may be feasible with appropriate perioperative management |
| No | Minor | **Lowest risk** – Resection is generally safe |

## Interpretation
- **High risk**: Portal hypertension + major hepatectomy carries substantial risk of postoperative liver decompensation. Non-surgical approaches (transplant evaluation, locoregional therapy) should be strongly considered.
- **Intermediate risk**: Portal hypertension + minor hepatectomy has elevated but potentially acceptable risk in selected patients. Transplant evaluation is preferred if the patient meets criteria.
- **Lower/Lowest risk**: Patients without portal hypertension have progressively lower risk, with resection being a reasonable curative option.

## Important Considerations
- Portal hypertension is a critical determinant of surgical risk in HCC patients
- The presence of clinically significant portal hypertension is generally considered a relative contraindication to major hepatectomy
- Results should be integrated with comprehensive clinical assessment and specialist input
- This tool should not be the sole determinant of treatment strategy or preoperative risk evaluation

## References
- Mazzaferro V, et al. Liver Decompensation Risk after Hepatectomy for Hepatocellular Carcinoma. MDCalc. https://www.mdcalc.com/calc/10052/liver-decompensation-risk-hepatectomy-hepatocellular-carcinoma-hcc
- Citterio D, et al. Risk Factors for Liver Decompensation After Resection of HCC. JAMA Surgery. 2016.

## How to Run

python "Liver Decompensation Risk after Hepatectomy for Hepatocellular Carcinoma HCC/scripts/main.py" --patient_id <PATIENT_ID>
