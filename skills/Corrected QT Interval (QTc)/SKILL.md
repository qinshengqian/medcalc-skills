---
name: Corrected QT Interval (QTc)
description: Calculates the rate-corrected QT interval using Bazett, Fridericia, and Framingham formulas to assess repolarization abnormality and proarrhythmia risk, especially before initiating antiarrhythmic therapy.
inputs:
  - name: qt_interval_ms
    type: float
    description: Measured QT interval in milliseconds
  - name: heart_rate_bpm
    type: float
    description: Heart rate in beats per minute
outputs:
  - name: qtc_bazett_ms
    type: float
    description: Corrected QT interval using Bazett's formula in milliseconds
  - name: qtc_fridericia_ms
    type: float
    description: Corrected QT interval using Fridericia's formula in milliseconds
  - name: qtc_framingham_ms
    type: float
    description: Corrected QT interval using Framingham formula in milliseconds
  - name: interpretation
    type: string
    description: Clinical interpretation based on preferred QTc method
---

# Corrected QT Interval (QTc)

## Description
The corrected QT interval (QTc) adjusts the measured QT interval for heart rate, since the QT interval normally shortens at faster heart rates and lengthens at slower rates. Three correction formulas are provided:
- **Bazett**: QTc = QT / √(RR) — most commonly used but overestimates at high HR
- **Fridericia**: QTc = QT / RR^(1/3) — more accurate at HR > 100 bpm
- **Framingham**: QTc = QT + 0.154 × (1 − RR) × 1000 — linear correction

## Clinical Use Case
Essential when evaluating a patient's ECG for risk of torsades de pointes or other arrhythmias, especially before initiating antiarrhythmic therapy. A raw QT that appears "normal" at a high heart rate may actually represent a dangerously prolonged QTc. At tachycardic rates, Fridericia's formula is preferred over Bazett's.

## Calculation Steps
1. Obtain the measured QT interval (ms) from the ECG
2. Obtain the heart rate (bpm) from the ECG or vital signs
3. Calculate the RR interval: RR (seconds) = 60 / heart_rate
4. Apply correction formulas:
   - Bazett: QTc = QT / √(RR)
   - Fridericia: QTc = QT / RR^(1/3)
   - Framingham: QTc = QT + 0.154 × (1 − RR) × 1000
5. At HR > 100 bpm, prefer Fridericia's formula
6. Interpret the result:
   - Normal QTc: < 440 ms (males), < 460 ms (females)
   - Borderline QTc: 440–470 ms
   - Prolonged QTc: > 470 ms — increased arrhythmia risk
   - Markedly prolonged: > 500 ms — high risk of torsades de pointes

## Interpretation
- A prolonged QTc indicates delayed ventricular repolarization, which increases the risk of torsades de pointes and other life-threatening arrhythmias.
- Antiarrhythmic drugs that further prolong QT (e.g., amiodarone, sotalol, dofetilide) should be used with extreme caution or avoided when QTc is prolonged.
- At markedly prolonged QTc (>500 ms), alternative agents or non-pharmacologic therapy should be considered.
- **Important**: Bazett's formula systematically overestimates QTc at high heart rates. Fridericia's formula is preferred when HR > 100 bpm.

## References
- Bazett HC. An analysis of the time-relations of electrocardiograms. Heart. 1920;7:353-370.
- Fridericia LS. Die Systolendauer im Elektrokardiogramm bei normalen Menschen und bei Herzkranken. Acta Med Scand. 1920;53:469-486.
- Sagie A et al. An improved method for adjusting the QT interval for heart rate (the Framingham Heart Study). Am J Cardiol. 1992;70:797-801.

## How to Run

bash
python "Corrected QT Interval (QTc)/scripts/main.py" --patient_id <PATIENT_ID>


The script retrieves the QT interval from the most recent ECG examination report and heart rate from vital signs, then calculates QTc using all three formulas. At HR > 100 bpm, Fridericia's formula is preferred as Bazett's tends to overestimate QTc at tachycardic rates.