---
name: Urine Anion Gap
description: Calculates the urine anion gap (UAG) to differentiate renal vs. extrarenal causes of non-anion gap metabolic acidosis
inputs:
  - name: urine_sodium
    type: float
    description: Urine sodium concentration in mEq/L
  - name: urine_potassium
    type: float
    description: Urine potassium concentration in mEq/L
  - name: urine_chloride
    type: float
    description: Urine chloride concentration in mEq/L
outputs:
  - name: urine_anion_gap
    type: float
    description: Urine anion gap in mEq/L
  - name: interpretation
    type: string
    description: Clinical interpretation of the UAG result
---

# Urine Anion Gap

## Description
The Urine Anion Gap (UAG) is a clinical tool used to help differentiate between renal and gastrointestinal (extrarenal) causes of non-anion gap (hyperchloremic) metabolic acidosis. It estimates the urine excretion of unmeasured anions (primarily ammonium, NH4+).

## Clinical Use Case
Use the UAG when a patient has a non-anion gap metabolic acidosis and you need to determine whether the kidneys are appropriately excreting acid (as NH4+) or whether there is a renal tubular acidosis contributing to the acidosis.

## Calculation Steps
1. Obtain urine electrolyte concentrations: Urine Na, Urine K, Urine Cl (all in mEq/L)
2. Calculate: **UAG = Urine Na + Urine K − Urine Cl**
3. Interpret the result in the context of a non-anion gap metabolic acidosis

## Interpretation
- **Negative UAG (typically < 0)**: Indicates appropriate renal acidification. The kidneys are excreting NH4+ (as NH4Cl), meaning Cl⁻ excretion exceeds Na⁺ + K⁺ excretion. This suggests an **extrarenal** cause of the NAGMA, such as:
  - Diarrhea (GI bicarbonate loss)
  - Pancreatic fistula
  - Ureteral diversion

- **Positive UAG (typically > 0)**: Indicates impaired renal acidification. The kidneys are NOT excreting adequate NH4+, meaning Na⁺ + K⁺ excretion exceeds Cl⁻ excretion. This suggests a **renal** cause of the NAGMA, such as:
  - Distal (Type 1) RTA
  - Proximal (Type 2) RTA (during bicarbonaturia phase)
  - Type 4 RTA (hypoaldosteronism)

- **UAG ≈ 0**: Indeterminate; consider urine osmolar gap or urine pH for further clarification

### Important Caveats
- UAG interpretation assumes the unmeasured urine cation is primarily NH4+; this assumption may be invalid if other unmeasured cations are present (e.g., lithium)
- In ketoacidosis, unmeasured urine ketones (β-hydroxybutyrate) can make the UAG falsely negative
- Volume status and diuretics can affect urine electrolyte concentrations

## References
1. Batlle DC, Hizon M, Cohen E, Gutterman C, Gupta R. The use of the urinary anion gap in the diagnosis of hyperchloremic metabolic acidosis. N Engl J Med. 1988;318(10):594-599.
2. Emmett M. Urinary anion gap in the diagnosis of hyperchloremic metabolic acidosis. Am J Kidney Dis. 2016;68(5):743-747.

## How to Run

python Urine\ Anion\ Gap/scripts/main.py --patient_id <PATIENT_ID>
