---
name: Serum Ascites Albumin Gradient (SAAG)
description: Calculates the SAAG to differentiate portal hypertension-related ascites from other causes of ascites
inputs:
  - name: serum_albumin
    type: float
    description: Serum albumin concentration in g/dL
  - name: ascitic_fluid_albumin
    type: float
    description: Ascitic fluid albumin concentration in g/dL
outputs:
  - name: saag
    type: float
    description: Serum Ascites Albumin Gradient in g/dL
  - name: interpretation
    type: string
    description: Clinical interpretation of the SAAG value
---

# Serum Ascites Albumin Gradient (SAAG)

## Description
The Serum Ascites Albumin Gradient (SAAG) is a calculated value used to determine the etiology of ascites. It is calculated by subtracting the ascitic fluid albumin concentration from the serum albumin concentration. SAAG has largely replaced the older transudate/exudate classification of ascites.

## Clinical Use Case
SAAG is used when evaluating a patient with ascites to differentiate between portal hypertension-related ascites and ascites due to other causes (e.g., peritoneal carcinomatosis, tuberculosis, nephrotic syndrome). This distinction guides further diagnostic workup and management.

## Calculation Steps
1. Obtain serum albumin value (g/dL) from a blood sample drawn at the same time as paracentesis
2. Obtain ascitic fluid albumin value (g/dL) from the paracentesis sample
3. Calculate SAAG = Serum Albumin - Ascitic Fluid Albumin

## Interpretation
- **SAAG ≥ 1.1 g/dL**: Indicates portal hypertension as the cause of ascites (e.g., cirrhosis, alcoholic hepatitis, cardiac ascites, Budd-Chiari syndrome). The gradient is high because portal hypertension increases hydrostatic pressure, pushing protein-poor fluid into the peritoneal cavity while albumin remains in the intravascular space.
- **SAAG < 1.1 g/dL**: Indicates ascites is NOT due to portal hypertension (e.g., peritoneal carcinomatosis, tuberculous peritonitis, pancreatic ascites, nephrotic syndrome, biliary leak). These conditions involve peritoneal inflammation or other mechanisms that produce protein-rich ascitic fluid.

## Important Notes
- Serum and ascitic fluid samples should ideally be obtained simultaneously for accurate results
- SAAG is not affected by diuretic therapy
- In patients with mixed causes of ascites, SAAG may still be ≥ 1.1 g/dL if portal hypertension is one component
- Chylous ascites may affect SAAG reliability

## References
1. Runyon BA. Management of adult patients with ascites due to cirrhosis: an update. Hepatology. 2009;49(6):2087-2107.
2. Pare P, Talbot G, Hoefs JC. Serum-ascites albumin concentration gradient: a physiologic approach to the differential diagnosis of ascites. Gastroenterology. 1983;85(2):240-244.
3. Williams JW, Simel DL. Does this patient have ascites? JAMA. 1992;267(19):2645-2648.

## How to Run
bash
python "Serum Ascites Albumin Gradient (SAAG)/scripts/main.py" --patient_id <PATIENT_ID>
