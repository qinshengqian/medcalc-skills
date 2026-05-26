---
name: Child-Pugh Score
description: Classifies the severity of chronic liver disease based on bilirubin, albumin, INR, ascites, and hepatic encephalopathy
inputs:
  - name: total_bilirubin
    type: float
    description: Total bilirubin in mg/dL
  - name: albumin
    type: float
    description: Serum albumin in g/dL
  - name: inr
    type: float
    description: International Normalized Ratio (INR)
  - name: ascites
    type: string
    description: Presence and severity of ascites (absent, mild/slight, moderate/severe)
  - name: hepatic_encephalopathy
    type: string
    description: Presence and grade of hepatic encephalopathy (absent, grade 1-2, grade 3-4)
outputs:
  - name: child_pugh_score
    type: integer
    description: Total Child-Pugh score (5-15)
  - name: child_pugh_class
    type: string
    description: Child-Pugh class (A, B, or C)
---

# Child-Pugh Score

## Description
The Child-Pugh (Child-Turcotte-Pugh) score is used to assess the severity of chronic liver disease and cirrhosis. It evaluates five clinical and laboratory parameters to classify patients into three classes (A, B, C) that correlate with prognosis and guide clinical decision-making, including chemotherapy dosing adjustments.

## Clinical Use Case
Used when assessing hepatic function before prescribing hepatotoxic or hepatically metabolized medications (e.g., chemotherapy), evaluating prognosis in cirrhosis, and determining suitability for surgical or transplant interventions.

## Calculation Steps
1. **Total Bilirubin (mg/dL):** <2 = 1 point; 2–3 = 2 points; >3 = 3 points
2. **Serum Albumin (g/dL):** >3.5 = 1 point; 2.8–3.5 = 2 points; <2.8 = 3 points
3. **INR:** <1.7 = 1 point; 1.7–2.2 = 2 points; >2.2 = 3 points
4. **Ascites:** Absent = 1 point; Mild/slight = 2 points; Moderate/severe = 3 points
5. **Hepatic Encephalopathy:** Absent = 1 point; Grade I–II = 2 points; Grade III–IV = 3 points
6. **Total Score** = sum of all five components (range 5–15)
7. **Classification:**
   - 5–6 points → Class A (well-compensated)
   - 7–9 points → Class B (significant functional compromise)
   - 10–15 points → Class C (decompensated)

## Interpretation
- **Class A (5–6):** Well-compensated liver disease; 1-year survival ~100%, 2-year survival ~85%. Standard dosing of hepatically metabolized drugs is generally acceptable.
- **Class B (7–9):** Significant functional compromise; 1-year survival ~80%, 2-year survival ~60%. Dose reductions of 25–50% for hepatically metabolized drugs are typically recommended.
- **Class C (10–15):** Decompensated disease; 1-year survival ~45%, 2-year survival ~35%. Generally avoid hepatically metabolized drugs or reduce doses by ≥50%.

## References
- Pugh RN, et al. Br J Surg. 1973;60(8):646-649.
- Child CG, Turcotte JG. Surgery and portal hypertension. In: The Liver and Portal Hypertension. 1964:50-64.

## How to Run
bash
python "Child-Pugh Score/scripts/main.py" --patient_id <PATIENT_ID>
