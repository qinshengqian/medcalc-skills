---
name: Glasgow-Imrie Criteria for Severity of Acute Pancreatitis
description: Assesses severity of acute pancreatitis based on 8 prognostic factors measured within 48 hours of admission. Score ≥ 3 indicates severe pancreatitis.
inputs:
  - name: age
    type: integer
    description: Patient age in years
  - name: wbc
    type: float
    description: White blood cell count in 10^9/L
  - name: glucose
    type: float
    description: Blood glucose in mg/dL
  - name: bun
    type: float
    description: Blood urea nitrogen in mg/dL
  - name: pao2
    type: float
    description: Arterial partial pressure of oxygen in mmHg
  - name: albumin
    type: float
    description: Serum albumin in g/dL
  - name: calcium
    type: float
    description: Serum calcium in mg/dL
  - name: ldh
    type: float
    description: Lactate dehydrogenase in IU/L
outputs:
  - name: glasgow_imrie_score
    type: integer
    description: Total Glasgow-Imrie score (0-8)
  - name: severity
    type: string
    description: Severity classification (Mild if score < 3, Severe if score ≥ 3)
---

# Glasgow-Imrie Criteria for Severity of Acute Pancreatitis

## Description
The Glasgow-Imrie (Imrie) Criteria is a prognostic scoring system used to assess the severity of acute pancreatitis within the first 48 hours of admission. It evaluates 8 laboratory and clinical parameters to classify pancreatitis as mild or severe.

## Clinical Use Case
Used early in the course of acute pancreatitis (within 48 hours of admission) to risk-stratify patients and guide level of care decisions. A score ≥ 3 indicates severe pancreatitis and warrants ICU-level monitoring and aggressive management.

## Calculation Steps
Each of the following 8 criteria is scored as 1 point if present, 0 if absent:

| Parameter | Threshold | Abnormal If |
|-----------|-----------|-------------|
| Age | > 55 years | Age > 55 |
| WBC | > 15 × 10⁹/L | WBC > 15 |
| Glucose | > 10 mmol/L (180 mg/dL) | Glucose > 180 mg/dL |
| Urea (BUN) | > 16 mmol/L (~45 mg/dL) | BUN > 45 mg/dL |
| PaO₂ | < 60 mmHg | PaO₂ < 60 mmHg |
| Albumin | < 32 g/L (3.2 g/dL) | Albumin < 3.2 g/dL |
| Calcium | < 2.0 mmol/L (8.0 mg/dL) | Calcium < 8.0 mg/dL |
| LDH | > 600 IU/L | LDH > 600 IU/L |

Total score = sum of points (range 0-8)

## Interpretation
- **Score 0-2**: Mild acute pancreatitis — typically self-limited, may be managed on general medical floor
- **Score ≥ 3**: Severe acute pancreatitis — associated with higher morbidity/mortality, requires ICU-level monitoring and aggressive supportive care

## References
- Imrie CW et al. A single-centre double-blind trial of Trasylol therapy in primary acute pancreatitis. Br J Surg. 1978;65(5):337-341.
- Blamey SL et al. Prognostic factors in acute pancreatitis. Gut. 1984;25(12):1340-1346.
- MDCalc: Glasgow-Imrie Criteria for Severity of Acute Pancreatitis

## How to Run
bash
python "Glasgow-Imrie Criteria for Severity of Acute Pancreatitis/scripts/main.py" --patient_id <PATIENT_ID>

