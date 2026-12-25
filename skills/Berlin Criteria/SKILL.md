---
name: Berlin Criteria for ARDS
description: Classifies Acute Respiratory Distress Syndrome (ARDS) severity based on the Berlin Definition using timing, imaging, origin of edema, and oxygenation (P/F ratio).
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR system
outputs:
  - name: acute_onset
    type: string
    description: Whether onset was within 1 week of clinical insult or new/worsening respiratory symptoms
  - name: bilateral_infiltrates
    type: string
    description: Whether bilateral opacities are present on imaging not fully explained by effusions, atelectasis, or nodules
  - name: not_cardiogenic
    type: string
    description: Whether respiratory failure is not fully explained by cardiac failure or fluid overload
  - name: pf_ratio
    type: float
    description: PaO2/FiO2 ratio in mmHg
  - name: meets_ards_criteria
    type: string
    description: Whether the patient meets all 4 Berlin criteria for ARDS diagnosis
  - name: ards_severity
    type: string
    description: ARDS severity classification - Mild (200 < P/F ≤ 300), Moderate (100 < P/F ≤ 200), Severe (P/F ≤ 100)
---

# Berlin Criteria for ARDS

## Description
The Berlin Definition (2012) establishes diagnostic criteria for Acute Respiratory Distress Syndrome (ARDS). It requires all four of the following: acute onset within 1 week, bilateral opacities on imaging not fully explained by other causes, respiratory failure not fully explained by cardiac failure or fluid overload, and impaired oxygenation measured by PaO2/FiO2 ratio with PEEP ≥ 5 cm H2O.

## Clinical Use Case
Used to diagnose and stage ARDS severity in patients with acute hypoxemic respiratory failure, guiding ventilation strategy, prone positioning decisions, and ECMO referral considerations.

## Calculation Steps
1. **Timing Criterion**: Confirm acute onset within 1 week of known clinical insult or new/worsening respiratory symptoms
2. **Imaging Criterion**: Identify bilateral opacities on chest radiograph or CT not fully explained by pleural effusions, atelectasis, or nodules
3. **Origin Criterion**: Exclude cardiac failure or fluid overload as the sole cause (use echocardiography or clinical assessment if needed)
4. **Oxygenation Criterion**: Calculate P/F ratio = PaO2 (mmHg) / FiO2 (fraction, not %). Must be measured with PEEP ≥ 5 cm H2O
5. **Classify Severity**:
   - Mild ARDS: 200 < P/F ≤ 300 mmHg
   - Moderate ARDS: 100 < P/F ≤ 200 mmHg
   - Severe ARDS: P/F ≤ 100 mmHg

## Interpretation
- All 4 criteria must be met for ARDS diagnosis
- Severity stratification directly impacts management: severe ARDS warrants prone positioning, lung-protective ventilation, and consideration of ECMO
- P/F ratio ≤ 100 with PEEP ≥ 5 indicates severe ARDS with mortality risk of 45%

## References
- ARDS Definition Task Force. Acute Respiratory Distress Syndrome: The Berlin Definition. JAMA. 2012;307(23):2526-2533.

## How to Run
bash
python "Berlin Criteria/scripts/main.py" --patient_id <PATIENT_ID>
