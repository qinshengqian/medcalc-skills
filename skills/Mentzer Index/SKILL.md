---
name: Mentzer Index
description: Differentiates iron deficiency anemia from thalassemia trait based on MCV and RBC count
inputs:
  - name: mcv
    type: float
    description: Mean Corpuscular Volume in fL
  - name: rbc
    type: float
    description: Red Blood Cell count in million/µL (x10^6/µL)
outputs:
  - name: mentzer_index
    type: float
    description: The Mentzer Index value (MCV/RBC)
  - name: interpretation
    type: string
    description: Clinical interpretation suggesting iron deficiency anemia or thalassemia trait
---

# Mentzer Index

## Description
The Mentzer Index is a simple calculated value used to help differentiate iron deficiency anemia from beta-thalassemia trait in patients with microcytic anemia. It was proposed by William Mentzer in 1973.

## Clinical Use Case
When a patient presents with microcytic anemia (low MCV), the Mentzer Index helps distinguish between the two most common causes: iron deficiency anemia and thalassemia trait. This is particularly important in populations where both conditions are prevalent, and in patients with underlying hemoglobinopathies like sickle cell disease where coexisting thalassemia trait may alter disease severity.

## Calculation Steps
1. Obtain the Mean Corpuscular Volume (MCV) in fL from the CBC
2. Obtain the Red Blood Cell (RBC) count in millions/µL (x10^6/µL) from the CBC
3. Calculate: Mentzer Index = MCV / RBC

## Interpretation
- **Mentzer Index < 13**: Suggests beta-thalassemia trait
  - Thalassemia trait typically produces more RBCs per unit volume, resulting in a lower ratio
- **Mentzer Index > 13**: Suggests iron deficiency anemia
  - Iron deficiency typically reduces RBC production, resulting in a higher ratio
- **Mentzer Index = 13**: Indeterminate - further workup needed (serum iron studies, hemoglobin electrophoresis, etc.)

Note: The Mentzer Index is a screening tool, not diagnostic. Confirmatory testing (iron studies, hemoglobin electrophoresis, genetic testing) should be performed for definitive diagnosis.

## References
1. Mentzer WC Jr. Differentiation of iron deficiency from thalassaemia trait. Lancet. 1973;1(7808):882.
2. Johnson CS, Tegos C, Beutler E. Thalassemia minor: routine erythrocyte measurements and differentiation from iron deficiency. Am J Clin Pathol. 1983;80(1):31-36.