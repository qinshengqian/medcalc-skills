---
name: Emory Model (TIPSS)
description: Predicts short-term mortality risk after Transjugular Intrahepatic Portosystemic Shunt (TIPS) placement based on bilirubin, ALT, hepatic encephalopathy, and procedural urgency.
inputs:
  - name: total_bilirubin
    type: float
    description: Total bilirubin in mg/dL
  - name: alt
    type: float
    description: Alanine aminotransferase (ALT) in U/L
  - name: hepatic_encephalopathy
    type: boolean
    description: Whether pre-TIPS hepatic encephalopathy is present (any grade)
  - name: tips_urgency
    type: string
    description: Urgency of TIPS procedure - 'Elective' or 'Urgent/Emergent'
outputs:
  - name: emory_score
    type: integer
    description: Emory Model score (0-8 points)
  - name: mortality_risk
    type: string
    description: Short-term mortality risk category (Low, Intermediate, High)
---

# Emory Model (TIPSS)

## Description
The Emory Model (TIPSS) predicts short-term mortality risk in patients undergoing Transjugular Intrahepatic Portosystemic Shunt (TIPS) placement. It was developed as a retrospective analysis of all patients undergoing TIPSS placement at one center over a 2½-year period. When compared to the MELD and Child-Pugh score, all three scoring systems predicted short-term mortality after TIPSS relatively consistently; however, long-term mortality prediction was not as accurate with the Emory score as with the MELD or Child-Pugh.

## Clinical Use Case
Used to assess whether a patient with cirrhosis is a suitable candidate for TIPS placement by estimating the likelihood of post-procedural survival. Helps guide decision-making between proceeding with TIPS versus continuing medical management (e.g., serial paracenteses for refractory ascites), particularly in patients with significant liver dysfunction, hepatic encephalopathy, or those requiring urgent shunt placement.

## Calculation Steps
The Emory Model assigns points for four adverse prognostic factors:

1. **Total Bilirubin > 3 mg/dL** → 2 points (severe cholestasis portends worse outcome)
2. **ALT > 80 U/L** → 2 points (significant hepatocellular injury portends worse outcome)
3. **Pre-TIPS Hepatic Encephalopathy (any grade)** → 2 points (HE worsens post-TIPS and signals poor reserve)
4. **Urgent/Emergent TIPS** → 2 points (emergency procedures carry higher peri-procedural risk)

Total score ranges from 0 to 8.

## Interpretation

| Score | Mortality Risk | Interpretation |
|-------|---------------|----------------|
| 0–2   | Low           | Acceptable post-TIPS survival; TIPS is a reasonable option |
| 4–6   | Intermediate  | Moderately increased mortality; TIPS may be considered with caution; optimize pre-procedure status |
| 8     | High          | Substantial post-TIPS mortality; TIPS generally not recommended; continue medical management |

## How to Run
bash
python "Emory Model (TIPSS)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Chalasani N et al. Determinants of mortality in patients with advanced cirrhosis after transjugular intrahepatic portosystemic shunting. Gastroenterology 2000; 118(1):138-44.
- Schepke M et al. Comparison of MELD, Child-Pugh, and Emory model for the prediction of survival in patients undergoing transjugular intrahepatic portosystemic shunting. Am J Gastroenterol 2003; 98(5):1167-74.
