---
name: BeAM Value
description: Calculates the Bedtime-to-Awakening Measurement (BeAM) to determine whether postprandial or basal dysglycemia dominates a patient's glucose pattern.
inputs:
  - name: bedtime_glucose
    type: float
    description: Bedtime glucose reading in mg/dL
  - name: fasting_glucose
    type: float
    description: Fasting (pre-breakfast) glucose reading in mg/dL
outputs:
  - name: beam_value
    type: float
    description: The BeAM value in mg/dL (bedtime glucose minus fasting glucose)
  - name: interpretation
    type: string
    description: Clinical interpretation of the BeAM value
---

# BeAM Value

## Description
The BeAM (Bedtime-to-Awakening Measurement) value quantifies the difference between a patient's bedtime glucose and their fasting (pre-breakfast) glucose. It helps clinicians determine whether postprandial hyperglycemia or basal insulin deficiency/dawn phenomenon is the dominant contributor to a patient's overall glycemic burden.

## Clinical Use Case
Use the BeAM Value when evaluating a patient with type 2 diabetes on basal insulin who has discordant bedtime and fasting glucose readings. This is especially useful when deciding whether to intensify postprandial coverage (e.g., adding GLP-1 RA, SGLT2 inhibitor, or prandial insulin) versus adjusting basal insulin.

## Calculation Steps
1. Obtain the patient's average bedtime glucose reading (mg/dL) from home glucose monitoring.
2. Obtain the patient's average fasting (pre-breakfast) glucose reading (mg/dL) from home glucose monitoring.
3. Calculate: BeAM = Bedtime Glucose − Fasting Glucose

## Interpretation
| BeAM Value | Pattern | Clinical Implication |
|------------|---------|---------------------|
| > 60 mg/dL | Postprandial Dominant | Bedtime readings far exceed fasting; focus on postprandial control. Consider adding a GLP-1 RA, SGLT2 inhibitor, or prandial insulin. |
| -30 to 60 mg/dL | Mixed / Balanced | No single dominant source; both basal and postprandial contributions are relevant. |
| < -30 mg/dL | Basal Deficient / Dawn Phenomenon | Fasting exceeds bedtime; suggests insufficient basal insulin or dawn phenomenon. Consider increasing basal insulin. |

## References
- Monnier L, et al. Diabetes Care. 2003;26(3):881-885.
- Riddle M, et al. Diabetes Care. 2011;34(11):2400-2402.

## How to Run
bash
python BeAM\ Value/scripts/main.py --patient_id <PATIENT_ID>

The script will retrieve relevant glucose data from the EHR and calculate the BeAM value. If home monitoring values are available from the clinical scenario, it will use those; otherwise, it will use laboratory data.