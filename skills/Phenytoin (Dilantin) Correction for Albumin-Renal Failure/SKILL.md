---
name: Phenytoin (Dilantin) Correction for Albumin/Renal Failure
description: Corrects serum phenytoin level for renal failure and/or hypoalbuminemia using the Sheiner-Tozer Equation.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR system
outputs:
  - name: corrected_phenytoin
    type: float
    description: The corrected total phenytoin level in µg/mL accounting for hypoalbuminemia and renal failure
  - name: renal_failure_flag
    type: boolean
    description: Whether CrCl < 20 mL/min, triggering the renal failure coefficient adjustment
  - name: albumin_coefficient
    type: float
    description: The albumin coefficient used (0.275 for normal renal function, 0.2 for renal failure)
---

# Phenytoin (Dilantin) Correction for Albumin/Renal Failure

## Description
Corrects serum phenytoin level for renal failure and/or hypoalbuminemia. Phenytoin is highly protein-bound (~90% to albumin). In hypoalbuminemia and/or renal failure, the free (active) fraction increases, making total phenytoin levels misleading. This calculator uses the Sheiner-Tozer Equation to estimate what the total phenytoin level would be if the patient had normal albumin and renal function.

## Clinical Use Case
Use in patients with albumin ≤ 3.2 g/dL (32 g/L) who are on phenytoin therapy. Essential when both hypoalbuminemia and renal impairment are present, as both conditions increase free phenytoin fraction.

## Calculation Steps

1. **Retrieve patient data**: Obtain total phenytoin level (µg/mL), albumin (g/dL), serum creatinine (mg/dL), weight (kg), age, and sex from EHR.
2. **Calculate Creatinine Clearance (Cockcroft-Gault)**:
   - CrCl = [(140 - age) × weight (kg) × (0.85 if female)] / (72 × SCr)
3. **Determine renal failure status**: CrCl < 20 mL/min → renal failure flag = Yes
4. **Select albumin coefficient**:
   - Normal renal function: coefficient = 0.275
   - Renal failure (CrCl < 20 mL/min): coefficient = 0.2
5. **Apply Sheiner-Tozer Equation**:
   - Corrected Phenytoin = Total Phenytoin / [(coefficient × Albumin) + 0.1]
6. **Estimate free phenytoin** (optional):
   - Free phenytoin ≈ Total phenytoin × 0.1 (normal binding)
   - In renal failure/hypoalbuminemia, free fraction is higher

## Interpretation
- Therapeutic total phenytoin range: 10–20 µg/mL
- Therapeutic free phenytoin range: 1–2 µg/mL
- A corrected level that falls within therapeutic range suggests the current dose is appropriate despite the low total level
- A corrected level above therapeutic range suggests risk of toxicity; dose reduction may be needed
- Whenever possible, a measured free phenytoin level should be utilized over a corrected level

## References
- Sheiner LB, Tozer TN. Clinical Pharmacokinetics: The Use of Plasma Concentrations of Drugs. In: Melmon KL, Morelli HF, eds. Clinical Pharmacology. 1978.
- MDCalc: Phenytoin (Dilantin) Correction for Albumin/Renal Failure (https://www.mdcalc.com/calc/333/phenytoin-dilantin-correction-albumin-renal-failure)

## How to Run
bash
python "Phenytoin (Dilantin) Correction for Albumin-Renal Failure/scripts/main.py" --patient_id <PATIENT_ID>
