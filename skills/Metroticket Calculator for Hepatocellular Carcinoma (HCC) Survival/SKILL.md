---
name: Metroticket Calculator for Hepatocellular Carcinoma (HCC) Survival
description: Predicts 3-year and 5-year post-transplant survival for patients with HCC based on tumor size, number of nodules, and vascular invasion status.
inputs:
  - name: size_of_largest_nodule_mm
    type: integer
    description: Size of the largest tumor nodule in millimeters
  - name: number_of_nodules
    type: integer
    description: Total number of tumor nodules
  - name: vascular_invasion
    type: integer
    description: Vascular invasion status (0=Unknown, 1=Absent, 2=Present)
outputs:
  - name: total_score
    type: integer
    description: Total Metroticket score combining size, nodule count, and vascular invasion points
  - name: predicted_3_year_survival
    type: float
    description: Predicted 3-year post-transplant survival percentage
  - name: predicted_5_year_survival
    type: float
    description: Predicted 5-year post-transplant survival percentage
---

# Metroticket Calculator for Hepatocellular Carcinoma (HCC) Survival

## Description
The Metroticket Calculator predicts 3-year and 5-year survival for patients with hepatocellular carcinoma (HCC) undergoing liver transplantation. It is based on the Metroticket model developed by Mazzaferro et al., which estimates post-transplant outcomes based on morphological tumor characteristics (size and number) and vascular invasion status.

## Clinical Use Case
This calculator is used when counseling HCC patients being considered for liver transplantation about their expected post-transplant survival. It helps determine whether a patient's tumor burden falls within acceptable limits for transplantation and provides prognostic estimates to guide shared decision-making. It is particularly useful for patients who may fall outside Milan criteria but within expanded criteria (up-to-seven rule).

## Calculation Steps
1. **Determine tumor size**: Record the size of the largest nodule in millimeters from the most recent imaging (CT/MRI). Post-treatment measurements take priority over baseline measurements for transplant planning.
2. **Count nodules**: Record the total number of tumor nodules identified on imaging.
3. **Assess vascular invasion**: Determine if macrovascular or microvascular invasion is present (Unknown=0, Absent=1, Present=2).
4. **Calculate total score**: Total Score = Size of largest nodule (cm) + 2 × (Number of nodules - 1) + 3 × (1 if vascular invasion present, else 0). Note: input size is in mm but must be converted to cm (divide by 10) before scoring.
5. **Estimate survival**: Map the total score to predicted 3-year and 5-year survival using the validated lookup table.

### Score-to-Survival Mapping
| Total Score | 5-Year Survival | 3-Year Survival |
|-------------|-----------------|-----------------|
| ≤ 7         | 75%             | 85%             |
| 8-10        | 70%             | 80%             |
| 11-15       | 60%             | 70%             |
| 16-20       | 50%             | 60%             |
| > 20        | max(30 - (score-20)×2, 10)% | 5yr + 10% (cap 85%) |

## Interpretation
- **5-year survival ≥ 50%**: Considered acceptable for transplantation; patient likely within or close to Milan criteria.
- **5-year survival 30-50%**: Borderline; expanded criteria may apply (up-to-seven rule); individualized decision.
- **5-year survival < 30%**: Generally outside acceptable transplant thresholds; alternative treatments should be prioritized.

## References
1. Mazzaferro V, et al. Predicting survival after liver transplantation in patients with hepatocellular carcinoma beyond the Milan criteria: a retrospective, exploratory analysis. Lancet Oncol. 2009;10(1):35-43.
2. Mazzaferro V, et al. Metroticket 2.0 Model for Analysis of Competing Risks of Death After Liver Transplantation for Hepatocellular Carcinoma. Gastroenterology. 2018;154(1):128-139.

## How to Run
bash
python "Metroticket Calculator for Hepatocellular Carcinoma (HCC) Survival/scripts/main.py" --patient_id <PATIENT_ID>
