---
name: Fractional Excretion of Urea (FEUrea)
description: Calculates the fractional excretion of urea to differentiate prerenal azotemia from intrinsic renal injury, especially useful when diuretics or sodium bicarbonate infusions confound FENa interpretation.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
outputs:
  - name: fe_urea_percent
    type: float
    description: Fractional excretion of urea as a percentage
  - name: interpretation
    type: string
    description: Clinical interpretation of the FEUrea result
---

# Fractional Excretion of Urea (FEUrea)

## Description
Fractional Excretion of Urea (FEUrea) calculates the percentage of filtered urea that is excreted in the urine. Unlike FENa, FEUrea is not significantly affected by diuretic use or sodium bicarbonate infusions, making it a more reliable discriminator between prerenal azotemia and acute tubular necrosis (ATN) in patients who have received these agents.

## Clinical Use Case
FEUrea is particularly useful when:
- The patient has received diuretics, which can falsely elevate FENa
- The patient has received sodium bicarbonate infusion, which confounds FENa interpretation
- There is clinical uncertainty about whether AKI is prerenal or intrinsic
- Differentiating prerenal azotemia (which may respond to volume resuscitation) from established ATN (which may require renal replacement therapy planning)

## Calculation Steps
1. Retrieve serum BUN (mg/dL), serum creatinine (mg/dL), urine urea nitrogen (mg/dL), and urine creatinine (mg/dL) from laboratory results
2. **Important**: In AKI with rapidly changing creatinine, use the CURRENT (most recent) serum creatinine — NOT the baseline/stable value. Using a baseline creatinine will falsely lower FEUrea and may incorrectly suggest prerenal physiology when intrinsic injury is present.
3. Apply the formula:
   FEUrea (%) = (Urine Urea Nitrogen × Serum Creatinine) / (Serum BUN × Urine Creatinine) × 100
4. When timestamps are unavailable and creatinine is rising in AKI, the script selects the highest serum creatinine value as the most current

## Interpretation
- FEUrea < 35%: Suggests prerenal azotemia — kidneys are still reabsorbing urea appropriately; volume resuscitation may be beneficial
- FEUrea 35-50%: Indeterminate zone — clinical correlation required
- FEUrea > 50%: Suggests intrinsic renal injury (ATN) — tubular damage causing impaired urea reabsorption; consider planning for renal replacement therapy

## References
- Carvounis CP, Nisar S, Guro-Razuman S. Significance of the fractional excretion of urea in the differential diagnosis of acute renal failure. Kidney Int. 2002;62(6):2223-2229.
- Pépin MN, Bouchard J, Legault L, Ethier J. Diagnostic performance of fractional excretion of urea and fractional excretion of sodium in the evaluations of acute kidney injury. Kidney Int. 2007;72(7):858-863.

## How to Run
bash
python "Fractional Excretion of Urea/scripts/main.py" --patient_id <PATIENT_ID>
