---
name: Padua Prediction Score for Risk of VTE
description: Assess venous thromboembolism (VTE) risk in hospitalized medical patients to guide prophylaxis decisions.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: total_score
    type: integer
    description: The total Padua Prediction Score (0-14)
  - name: risk_category
    type: string
    description: "Risk category: 'High Risk' (score >= 4) or 'Low Risk' (score < 4)"
  - name: recommendation
    type: string
    description: Prophylaxis recommendation based on risk category
---

# Padua Prediction Score for Risk of VTE

## Description
The Padua Prediction Score (also known as the Padua Risk Assessment Model) is a validated clinical prediction rule for assessing the risk of venous thromboembolism (VTE) in acutely ill hospitalized medical patients. It helps guide the decision between pharmacologic and mechanical thromboprophylaxis.

## Clinical Use Case
Used at hospital admission for medical (non-surgical) patients to determine VTE risk and appropriate prophylaxis strategy. Recommended by ACCP guidelines (CHEST 2012) for VTE risk assessment in medical inpatients.

## Calculation Steps
The score consists of 11 items divided into high-risk (3 points each) and lower-risk (1 point each) categories:

### High-Risk Factors (3 points each):
1. **Active cancer** – Patient has local or distant metastases and/or has received chemotherapy or radiotherapy within the past 6 months (3 points)
2. **Previous VTE** – Excluding superficial vein thrombosis (3 points)
3. **Reduced mobility** – Bed rest >3 days, or inability to walk without assistance (3 points)
4. **Known thrombophilic condition** – e.g., antithrombin deficiency, protein C/S deficiency, factor V Leiden, prothrombin mutation, antiphospholipid syndrome (3 points)

### Lower-Risk Factors (1 point each):
5. **Recent trauma and/or surgery** – Within the past 1 month (1 point)
6. **Age ≥70 years** (1 point)
7. **Heart and/or respiratory failure** (1 point)
8. **Acute myocardial infarction or ischemic stroke** (1 point)
9. **Acute infection and/or rheumatologic disorder** (1 point)
10. **Obesity** – BMI ≥30 kg/m² (1 point)
11. **Ongoing hormonal treatment** – e.g., oral contraceptives, hormone replacement therapy (1 point)

## Interpretation
- **Score ≥4**: HIGH RISK for VTE → Pharmacologic thromboprophylaxis is recommended (unless contraindicated, e.g., active bleeding, severe thrombocytopenia)
- **Score <4**: LOW RISK for VTE → Mechanical prophylaxis (e.g., intermittent pneumatic compression, graduated compression stockings) may be sufficient

## References
- Barbar S, Noventa F, Rossetto V, et al. A risk assessment model for the identification of hospitalized medical patients at risk for venous thromboembolism: the Padua Prediction Score. J Thromb Haemost. 2010;8(11):2450-2457.
- Kahn SR, Lim W, Dunn AS, et al. Prevention of VTE in nonsurgical patients: Antithrombotic Therapy and Prevention of Thrombosis, 9th ed: American College of Chest Physicians Evidence-Based Clinical Practice Guidelines. Chest. 2012;141(2 Suppl):e195S-e226S.

## How to Run
bash
python "Padua Prediction Score for Risk of VTE/scripts/main.py" --patient_id <PATIENT_ID>
