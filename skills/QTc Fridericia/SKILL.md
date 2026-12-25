---
name: QTc (Fridericia)
description: Corrects the QT interval for heart rate using the Fridericia formula (QTc = QT / RR^(1/3)), providing a more accurate assessment of repolarization time at elevated heart rates compared to Bazett correction.
inputs:
  - name: qt_interval
    type: float
    description: QT interval in milliseconds from ECG
  - name: heart_rate
    type: float
    description: Heart rate in beats per minute
outputs:
  - name: qtc_fridericia
    type: float
    description: Corrected QT interval in milliseconds using Fridericia formula
---

# QTc (Fridericia)

## Description
The Fridericia correction formula adjusts the QT interval for heart rate, providing a more accurate estimate of cardiac repolarization time. The formula is:

**QTc = QT / RR^(1/3)**

where QT is in milliseconds and RR is the RR interval in seconds (RR = 60/HR).

## Clinical Use Case
The Fridericia correction is preferred over Bazett at heart rates significantly above or below 60 bpm, as it provides a more stable correction across a wider range of heart rates. It is particularly useful in:
- Patients with tachycardia (like this TLS patient at 110 bpm)
- Assessing arrhythmia risk in the setting of electrolyte disturbances (hypocalcemia, hyperkalemia)
- Monitoring drug-induced QT prolongation
- Evaluating risk of torsades de pointes

## Calculation Steps
1. Obtain QT interval from ECG (in milliseconds)
2. Obtain heart rate (in bpm)
3. Calculate RR interval: RR = 60 / HR (in seconds)
4. Apply Fridericia formula: QTc = QT / RR^(1/3)
5. Interpret result based on sex-specific thresholds

## Interpretation
| QTc (Fridericia) | Males | Females |
|---|---|---|
| Normal | < 430 ms | < 450 ms |
| Borderline | 430-450 ms | 450-470 ms |
| Prolonged | 450-500 ms | 470-500 ms |
| High Risk (Torsades) | ≥ 500 ms | ≥ 500 ms |

A prolonged QTc in the setting of electrolyte disturbances (hypocalcemia, hyperkalemia) significantly increases the risk of life-threatening arrhythmias including torsades de pointes.

## References
- Fridericia LS. Die Systolendauer im Elektrokardiogramm bei normalen Menschen und bei Herzkranken. Acta Med Scand. 1920;53:469-486.
- Rautaharju PM et al. AHA/ACCF/HRS Recommendations for the Standardization and Interpretation of the ECG. Circulation. 2009;119:e241-e250.

## How to Run
bash
python QTc\ Fridericia/scripts/main.py --patient_id <PATIENT_ID>
