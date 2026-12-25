---
name: Nutritional Risk Index (NRI)
description: Quantifies malnutrition severity using serum albumin and weight ratio (current/usual), validated in many populations including surgical and oncology patients.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to query EHR data
  - name: usual_weight_kg
    type: float
    description: Optional. Usual (baseline) body weight in kg. If not provided, the earliest recorded weight in the EHR is used as a proxy.
outputs:
  - name: nri_score
    type: float
    description: The calculated Nutritional Risk Index value
  - name: severity
    type: string
    description: Classification of nutritional risk (No risk, Mild risk, Moderate risk, Severe risk)
---

# Nutritional Risk Index (NRI)

## Description
The Nutritional Risk Index (NRI) is a validated tool that quantifies the severity of malnutrition using serum albumin levels and the ratio of current weight to usual (stable) body weight. It was originally developed by Buzby et al. and has been validated across multiple patient populations, including surgical, oncology, and hospitalized patients.

## Clinical Use Case
- Assessing nutritional depletion severity in hospitalized or at-risk patients
- Guiding the intensity of nutrition support (oral supplementation vs. enteral/parenteral nutrition)
- Determining reassessment frequency for malnourished patients
- Evaluating treatment tolerance readiness in oncology patients
- Prognostic stratification for surgical outcomes

## Calculation Steps
1. Retrieve serum albumin (g/dL) from laboratory_result table where test_item_name ILIKE '%albumin%'
2. Retrieve current weight (kg) from the most recent vital_signs record
3. Determine usual weight: Use the earliest recorded weight in vital_signs as a proxy for usual/stable weight. If only one weight is available, assume usual weight equals current weight (this yields a conservative NRI that may underestimate risk if significant weight loss has occurred)
4. Apply the formula: **NRI = (1.519 × Serum Albumin in g/L) + (41.7 × Current Weight / Usual Weight)**. Note: Albumin from the EHR is in g/dL and must be converted to g/L by multiplying by 10 before applying the formula.
5. Classify severity based on standard cutoffs

## Interpretation
| NRI Score | Severity Category | Clinical Implication |
|-----------|-------------------|---------------------|
| ≥ 100 | No nutritional risk | Well-nourished; routine monitoring |
| 97.5 – 100 | Mild nutritional risk | Consider oral supplementation; reassess periodically |
| 83.5 – 97.5 | Moderate nutritional risk | Active nutrition support needed; dietitian consult; reassess frequently |
| < 83.5 | Severe nutritional risk | Intensive nutrition support (enteral/parenteral); close monitoring; reassess very frequently |

## Limitations
- NRI may underestimate malnutrition in obese patients who have lost significant weight
- If usual weight is unavailable and current weight is used as a proxy, the NRI will be inflated (less severe) since the weight ratio becomes 1.0
- Serum albumin can be affected by non-nutritional factors (inflammation, hydration status, liver disease, renal disease)
- Does not account for recent acute fluid shifts

## How to Run
bash
python "Nutritional Risk Index (NRI)/scripts/main.py" --patient_id <PATIENT_ID> [--usual_weight_kg <USUAL_WEIGHT>]

If `--usual_weight_kg` is not provided, the earliest recorded weight in the EHR is used as a proxy for usual weight. When only one weight record exists, current weight is used as usual weight (note: this may underestimate nutritional risk).


## References
- Buzby GP, et al. Prognostic nutritional index in gastrointestinal surgery. Am J Surg. 1980;139(1):160-167.
- Adejumo OL, et al. Nutritional Risk Index Predicts Mortality in Hospitalized Patients. 2015.
- MDcalc: Nutritional Risk Index (NRI) - https://www.mdcalc.com/calc/10202/nutritional-risk-index-nri