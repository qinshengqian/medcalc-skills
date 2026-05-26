---
name: Predicting Ionized Hypocalcemia in Critical Care
description: Estimates ionized calcium (ICa) from total calcium, albumin, and anion gap components (Na, Cl, tCO2) using the validated Yap-Goldwasser ICa model, with 95% prediction interval and hypocalcemia risk assessment.
inputs:
  - name: total_calcium
    type: float
    description: Total serum calcium in mg/dL
  - name: albumin
    type: float
    description: Serum albumin in g/dL
  - name: sodium
    type: float
    description: Serum sodium in mEq/L
  - name: chloride
    type: float
    description: Serum chloride in mEq/L
  - name: total_co2
    type: float
    description: Total CO2 (bicarbonate) in mEq/L
outputs:
  - name: predicted_ica
    type: float
    description: Predicted ionized calcium in mmol/L
  - name: ica_lower
    type: float
    description: Lower bound of 95% prediction interval in mmol/L
  - name: ica_upper
    type: float
    description: Upper bound of 95% prediction interval in mmol/L
  - name: hypocalcemia_risk
    type: string
    description: Risk category for ionized hypocalcemia
  - name: prob_hypocalcemia
    type: float
    description: Estimated probability of ICa < 1.11 mmol/L
---

# Predicting Ionized Hypocalcemia in Critical Care

## Description
This calculator uses the validated Yap-Goldwasser ICa model to estimate a critically ill patient's ionized calcium (ICa) concentration from routinely available laboratory values: total calcium, albumin, and the three components of the anion gap (sodium, chloride, total CO2). It provides a point prediction with a 95% prediction interval and assesses the probability of ionized hypocalcemia (ICa < 1.11 mmol/L).

## Clinical Use Case
Ionized hypocalcemia is common in critically ill patients, especially those receiving massive transfusion of citrated blood products, those with sepsis, renal failure, or severe trauma. Direct ICa measurement may not always be immediately available. This model helps clinicians estimate ICa and identify patients at risk for ionized hypocalcemia who may need confirmatory testing and proactive calcium replacement.

## Calculation Steps
1. **Convert units**: Total calcium from mg/dL to mmol/L (× 0.2495); Albumin from g/dL to g/L (× 10)
2. **Apply the ICa model equation**:
   
   ICa (mmol/L) = 0.219 + 0.365 × TCa − 0.0034 × Albumin − 0.0042 × Na + 0.0073 × Cl + 0.0047 × tCO2
   
   where all inputs are in mmol/L (or g/L for albumin)
3. **Calculate the 95% prediction interval**: ± 0.115 mmol/L around the point estimate
4. **Assess hypocalcemia risk**:
   - Normal ICa range: 1.15–1.29 mmol/L
   - Hypocalcemia threshold: ICa < 1.11 mmol/L
   - Estimate probability of true hypocalcemia based on the prediction interval
5. **Calculate anion gap**: Na − Cl − tCO2 (for context)
6. **Calculate corrected total calcium** (Payne formula) for comparison: cTCa = TCa + 0.02 × (40 − Albumin_g_L)

## Interpretation
- **Predicted ICa < 1.11 mmol/L**: High risk — ionized hypocalcemia likely; initiate/escalate calcium replacement
- **Predicted ICa 1.11–1.15 mmol/L**: Moderate-high risk — borderline hypocalcemia; obtain direct ICa measurement; consider prophylactic calcium in high-risk settings (e.g., massive transfusion)
- **Predicted ICa 1.15–1.29 mmol/L**: Normal range — low risk in isolation, but monitor in context of ongoing citrate exposure
- **Lower 95% PI bound < 1.11 mmol/L**: Significant probability of true hypocalcemia even if point estimate is above threshold; heightened vigilance warranted

In the context of massive transfusion:
- Citrate in blood products chelates ionized calcium, causing ICa to drop further
- A patient with borderline-predicted ICa is at high risk of developing clinically significant hypocalcemia
- Proactive calcium replacement (calcium gluconate or calcium chloride) is recommended before cardiac dysfunction develops

## How to Run
bash
python Predicting\ Ionized\ Hypocalcemia\ in\ Critical\ Care/scripts/main.py --patient_id <PATIENT_ID>


## References
1. Yap E, Roche-Recinos A, Goldwasser P. Predicting ionized hypocalcemia in critical care: an improved method based on the anion gap. J Appl Lab Med. 2020;5(1):4-14. doi:10.1373/jalm.2019.029314
2. Yap E, Melaku Y, Puri I, Ouyang J, Goldwasser P. Predicting ionized hypocalcemia: External validation of an ionized calcium prediction model in patients with COVID-19 and renal failure. Ann Clin Biochem. 2022;59(2):110-115. doi:10.1177/00045632211049983
