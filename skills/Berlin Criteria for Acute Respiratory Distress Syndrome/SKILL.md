---
name: Berlin Criteria for Acute Respiratory Distress Syndrome
description: Assesses whether a patient meets the Berlin Definition criteria for ARDS and classifies severity as mild, moderate, or severe based on PaO2/FiO2 ratio.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: meets_timing_criteria
    type: boolean
    description: Whether symptom onset or clinical insult occurred within 1 week
  - name: meets_imaging_criteria
    type: boolean
    description: Whether bilateral opacities are present on chest imaging not fully explained by effusions, atelectasis, or nodules
  - name: meets_edema_criteria
    type: boolean
    description: Whether respiratory failure is not fully explained by cardiac failure or fluid overload
  - name: pao2_fio2_ratio
    type: float
    description: The calculated PaO2/FiO2 ratio in mmHg
  - name: ards_severity
    type: string
    description: Classification of ARDS severity - Mild (200 < PF ≤ 300), Moderate (100 < PF ≤ 200), or Severe (PF ≤ 100)
  - name: ards_diagnosed
    type: boolean
    description: Whether all four Berlin criteria are met confirming ARDS diagnosis
---

# Berlin Criteria for Acute Respiratory Distress Syndrome

## Description
The Berlin Definition (2012) is the internationally accepted standard for diagnosing ARDS. It requires all four criteria to be met: timing, imaging, origin of edema, and oxygenation.

## Clinical Use Case
Used in the ICU setting when a patient presents with acute hypoxemic respiratory failure and bilateral pulmonary infiltrates to formally diagnose ARDS and classify its severity, which guides management and prognosis.

## Calculation Steps
1. **Timing Criterion**: Confirm onset of respiratory symptoms or known clinical insult within 1 week.
2. **Imaging Criterion**: Confirm bilateral opacities on chest radiograph or CT not fully explained by pleural effusions, lung collapse, or nodules.
3. **Edema Origin Criterion**: Confirm respiratory failure is not fully explained by cardiac failure or fluid overload. Assessed via a tiered approach: (a) echocardiogram if available, (b) chest imaging evidence (e.g., normal heart size, non-cardiogenic interpretation), (c) diagnostic records (absence of heart failure diagnosis with ARDS/sepsis/pneumonia as primary etiology).
4. **Oxygenation Criterion**: Calculate PaO2/FiO2 ratio on PEEP ≥5 cmH2O:
   - **Mild ARDS**: 200 < PaO2/FiO2 ≤ 300 mmHg
   - **Moderate ARDS**: 100 < PaO2/FiO2 ≤ 200 mmHg
   - **Severe ARDS**: PaO2/FiO2 ≤ 100 mmHg
5. **Diagnosis**: ARDS is diagnosed only if ALL four criteria are met.

## Interpretation
- **Mild ARDS** (PF 201-300): Hospital mortality ~27%
- **Moderate ARDS** (PF 101-200): Hospital mortality ~32%
- **Severe ARDS** (PF ≤100): Hospital mortality ~45%
Severe ARDS may warrant consideration of rescue therapies (prone positioning, neuromuscular blockade, inhaled pulmonary vasodilators, ECMO).

## References
- ARDS Definition Task Force. Acute Respiratory Distress Syndrome: The Berlin Definition. JAMA. 2012;307(23):2526-2533.

## How to Run
bash
python "Berlin Criteria for Acute Respiratory Distress Syndrome/scripts/main.py" --patient_id <PATIENT_ID> [--fio2 <PERCENT>] [--peep <CMH2O>]

Optional arguments:
- `--fio2`: FiO2 as percentage (e.g., 80 for 80%). Used as fallback if not found in EHR database.
- `--peep`: PEEP in cmH2O. Used as fallback if not found in EHR database.

The script will automatically query the EHR database for:
1. **Timing**: Admission record (chief_complaints, present_illness) for symptom duration ≤ 7 days
2. **Imaging**: Chest X-ray/CT reports for bilateral opacities not explained by effusions/atelectasis/nodules
3. **Edema origin**: Tiered assessment — (a) echocardiogram for cardiac function, (b) chest imaging for non-cardiogenic evidence (normal heart size, non-cardiogenic interpretation), (c) diagnostic records for absence of heart failure with ARDS/sepsis/pneumonia as primary etiology
4. **Oxygenation**: Lab results (PaO2, FiO2) and ventilator orders (PEEP) to calculate P/F ratio; handles multiple ABGs with null report times by preserving SQL ordering. If FiO2/PEEP not found in EHR, CLI-provided values are used as fallback.

All four criteria must be met AND PEEP ≥ 5 cmH2O for formal ARDS diagnosis per Berlin Definition.
