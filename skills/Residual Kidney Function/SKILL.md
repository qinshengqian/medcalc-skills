---
name: Residual Kidney Function
description: Calculates residual kidney function (RKF) as the average of 24-hour creatinine clearance and urea clearance, providing a more accurate estimate of true GFR than either clearance alone.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier used to retrieve lab values from the EHR database
outputs:
  - name: creatinine_clearance
    type: float
    description: 24-hour creatinine clearance in mL/min calculated from urine and serum data
  - name: urea_clearance
    type: float
    description: 24-hour urea clearance in mL/min calculated from urine and serum data
  - name: residual_kidney_function
    type: float
    description: Average of creatinine clearance and urea clearance in mL/min, representing the estimated true GFR
---

# Residual Kidney Function

## Description
Residual Kidney Function (RKF) is calculated as the average of 24-hour creatinine clearance and 24-hour urea clearance. This provides a more accurate estimate of true glomerular filtration rate than either clearance measurement alone, because creatinine clearance tends to overestimate GFR (due to tubular secretion of creatinine) while urea clearance tends to underestimate GFR (due to tubular reabsorption of urea). The average of the two cancels out these opposing errors, yielding a value closer to the true GFR.

## Clinical Use Case
- Estimating true GFR in patients with acute kidney injury (AKI) on chronic kidney disease (CKD) where static eGFR equations are unreliable
- Counseling patients about prognosis and timing of dialysis initiation
- Refining medication dosing when filtration is actively changing
- Quantifying remaining native kidney function to guide shared decision-making around conservative management versus renal replacement therapy
- Complementing measured CrCl from 24-hour urine collections with a more physiologically accurate estimate

## Calculation Steps
1. Retrieve 24-hour urine collection data: urine volume (mL/24h), urine creatinine (mg/dL), urine urea nitrogen (mg/dL)
2. Retrieve concurrent serum values: serum creatinine (mg/dL), blood urea nitrogen (mg/dL)
3. Calculate creatinine clearance: CrCl = (Urine_Cr × Urine_Volume) / (Serum_Cr × 1440)
4. Calculate urea clearance: Urea_Cl = (Urine_Urea_N × Urine_Volume) / (BUN × 1440)
5. Calculate RKF: RKF = (CrCl + Urea_Cl) / 2

## Interpretation
- RKF < 15 mL/min: Severely reduced residual function; dialysis planning should be actively discussed
- RKF 15–29 mL/min: Significantly reduced function; close monitoring and medication adjustment essential
- RKF 30–59 mL/min: Moderately reduced; medication dosing adjustments likely needed
- RKF ≥ 60 mL/min: Mildly reduced or preserved function

Note: In CKD patients, urea clearance is often substantially lower than creatinine clearance due to enhanced tubular reabsorption of urea. This means RKF will typically be lower than CrCl alone, and the discrepancy between CrCl and RKF increases with advancing CKD stage.

## How to Run
bash
python "Residual Kidney Function/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Vanholder R, Van Biesen W, Lameire N. What is the renal replacement therapy of choice? Residual renal function is the key. Nephrol Dial Transplant. 2005;20(9):1853-1856.
- Termorshuizen F, Dekker FW, van Manen JG, et al. Relative contribution of residual renal function and different measures of adequacy to survival in hemodialysis patients: an analysis of the Netherlands Cooperative Study on the Adequacy of Dialysis (NECOSAD)-2. J Am Soc Nephrol. 2004;15(4):1061-1070.
- Chatrenet A, Debré B, Zingraff J, Jungers P. Assessment of residual renal function in dialyzed patients. Kidney Int Suppl. 1993;41:S70-S73.