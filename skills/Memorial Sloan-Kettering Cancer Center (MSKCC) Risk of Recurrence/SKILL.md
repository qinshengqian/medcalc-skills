---
name: Memorial Sloan-Kettering Cancer Center (MSKCC) Risk of Recurrence
description: Predicts the 5-year probability of treatment failure among patients with newly diagnosed renal cell carcinoma (RCC) after nephrectomy.
inputs:
  - name: histology
    type: string
    description: Tumor histology subtype (None, Chromophobe, Conventional, Papillary)
  - name: symptoms
    type: string
    description: Symptom classification at presentation (None, Incidental, Local, Systemic)
  - name: tumor_size
    type: float
    description: Tumor size in centimeters (largest dimension)
  - name: pathologic_stage
    type: string
    description: Pathologic T stage (pT1, pT2, pT3a, pT3b/c)
outputs:
  - name: total_points
    type: float
    description: Total MSKCC risk score in points
  - name: recurrence_free_probability
    type: float
    description: Predicted 5-year recurrence-free probability (percentage)
  - name: treatment_failure_probability
    type: float
    description: Predicted 5-year treatment failure probability (percentage)
---

# Memorial Sloan-Kettering Cancer Center (MSKCC) Risk of Recurrence

## Description
The MSKCC Risk of Recurrence nomogram predicts the 5-year probability of treatment failure among patients with newly diagnosed renal cell carcinoma (RCC) who have undergone nephrectomy. It integrates tumor histology, presenting symptoms, tumor size, and pathologic T stage to provide an individualized estimate of recurrence risk.

## Clinical Use Case
This calculator is used after nephrectomy for localized RCC to:
- Counsel patients regarding their prognosis
- Guide surveillance intensity (visit frequency, imaging schedule)
- Inform adjuvant therapy decisions (e.g., pembrolizumab eligibility)
- Identify candidates for clinical trial enrollment

## Calculation Steps
1. **Assign points for histology**: Conventional (clear cell) = 4 points; Chromophobe = 0; Papillary = 0; None = 0
2. **Assign points for symptoms**: Incidental = 0; Local = 1; Systemic = 2; None = 0
3. **Calculate tumor size points**: Continuous variable; points = max(0, (tumor_size - 3) × 0.6)
4. **Assign points for pathologic T stage**: pT1 = 0; pT2 = 1.5; pT3a = 2.5; pT3b/c = 4
5. **Sum total points** across all four variables
6. **Map total points to 5-year recurrence-free probability** using nomogram calibration:
   - ≤2 points → 95% recurrence-free
   - 2–4 points → 85%
   - 4–6 points → 70%
   - 6–8 points → 50%
   - >8 points → 30%
7. **Treatment failure probability** = 100% − recurrence-free probability

## Interpretation
- Higher total points indicate greater risk of recurrence
- 5-year treatment failure probability >50% suggests high-risk disease warranting consideration of adjuvant therapy and intensified surveillance
- Results should be interpreted alongside other prognostic models (e.g., Leibovich, SSIGN) for comprehensive risk assessment

## References
- Sorbellini M, Kattan MW, Snyder ME, et al. A postoperative prognostic nomogram predicting recurrence for patients with conventional clear cell renal cell carcinoma. J Urol. 2005;173(1):48-51.
- Kattan MW, Reuter V, Motzer RJ, et al. A postoperative prognostic nomogram for renal cell carcinoma. J Urol. 2001;166(1):63-67.

## How to Run
bash
python "Memorial Sloan-Kettering Cancer Center (MSKCC) Risk of Recurrence/scripts/main.py" --patient_id <PATIENT_ID>

Optional fallback arguments (used when data cannot be extracted from EHR):
  --tumor_size <float>       Tumor size in cm
  --pathologic_stage <str>   Pathologic T stage (e.g., pT1, pT2, pT3a, pT3b/c)
  --histology <str>          Histology subtype (None, Chromophobe, Conventional, Papillary)
  --symptoms <str>           Symptom classification (None, Incidental, Local, Systemic)
