---
name: Fuhrman Nuclear Grade for Clear Cell Renal Carcinoma
description: Confirms and classifies the Fuhrman nuclear grade for clear cell renal cell carcinoma based on pathology documentation and nuclear feature description.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: fuhrman_grade
    type: integer
    description: The confirmed Fuhrman nuclear grade (I, II, III, or IV)
  - name: nuclear_diameter
    type: string
    description: Description of nuclear diameter corresponding to the grade
  - name: nuclear_shape
    type: string
    description: Description of nuclear shape corresponding to the grade
  - name: nucleoli_description
    type: string
    description: Description of nucleolar prominence corresponding to the grade
  - name: grade_interpretation
    type: string
    description: Clinical interpretation of the grade (low-grade vs high-grade)
---

# Fuhrman Nuclear Grade for Clear Cell Renal Carcinoma

## Description
The Fuhrman nuclear grading system is a 4-tier prognostic grading system specific to clear cell renal cell carcinoma (ccRCC). It classifies tumor aggressiveness based on three nuclear morphological features observed under microscopy: nuclear size (diameter), nuclear shape (outline regularity), and nucleolar prominence (visibility at different magnifications).

## Clinical Use Case
This calculator is used to confirm and document the Fuhrman nuclear grade for patients with clear cell renal cell carcinoma after pathological review of nephrectomy specimens. The grade is a critical component of several prognostic models including the UISS (UCLA Integrated Staging System), SSIGN Score, and Leibovich Score, and directly impacts surveillance planning and risk stratification.

## Calculation Steps
1. Query the EHR for pathology-related examination reports and diagnostic records for the specified patient.
2. Extract Fuhrman grade information from the pathology documentation (typically found in medical_history, exam_findings, or exam_conclusion fields of examination reports, or in diagnostic record names).
3. If an explicit Fuhrman grade is documented, confirm it against the grading criteria based on described nuclear features.
4. If nuclear features are described but no explicit grade is given, classify the grade based on the following criteria:
   - **Grade I**: Small nuclei (~10µm), round and uniform shape, absent or inconspicuous nucleoli
   - **Grade II**: Larger nuclei (~15µm), slight irregularities in outline, nucleoli visible at x400 magnification
   - **Grade III**: Even larger nuclei (~20µm), obvious irregular outline, prominent nucleoli at x100 magnification
   - **Grade IV**: Bizarre often multilobed nuclei and/or spindle cells present
5. Provide the confirmed grade along with the corresponding nuclear feature descriptions and clinical interpretation.

## Interpretation
- **Grade I**: Low-grade tumor, favorable prognosis
- **Grade II**: Low-grade tumor, intermediate-favorable prognosis
- **Grade III**: High-grade tumor, intermediate-poor prognosis
- **Grade IV**: High-grade tumor, poor prognosis

Grades I-II are considered low-grade with relatively good prognosis, while Grades III-IV are considered high-grade with poorer prognosis and higher risk of progression and metastasis.

## Important Notes
- The Fuhrman grading system is specific to clear cell RCC and should not be applied to other RCC subtypes (papillary, chromophobe, etc.). For non-clear cell RCC, the WHO/ISUP grading system is preferred.
- The Fuhrman grade is assigned by a pathologist based on microscopic evaluation and cannot be independently recalculated without histological review.
- If the grade is already documented in the pathology report, it should be confirmed against described nuclear features rather than reassigned.
- The Fuhrman system has been largely replaced by the WHO/ISUP grading system in modern practice, but remains a component of several validated prognostic models (UISS, SSIGN, Leibovich).

## References
- Fuhrman SA, Lasky LC, Limas C. Prognostic significance of morphologic parameters in renal cell carcinoma. Am J Surg Pathol. 1982;6(7):655-663.
- Delahunt B, et al. Grading of clear cell renal cell carcinoma should be based on nucleolar prominence. Am J Surg Pathol. 2011;35(8):1134-1139.
- MDCalc: Fuhrman Nuclear Grade for Clear Cell Renal Carcinoma. https://www.mdcalc.com/calc/3012/fuhrman-nuclear-grade-clear-cell-renal-carcinoma

## How to Run
bash
python "Fuhrman Nuclear Grade for Clear Cell Renal Carcinoma/scripts/main.py" --patient_id <PATIENT_ID>

If the Fuhrman grade is known from an external pathology report but not found in the EHR, it can be provided directly:
bash
python "Fuhrman Nuclear Grade for Clear Cell Renal Carcinoma/scripts/main.py" --patient_id <PATIENT_ID> --fuhrman_grade <1|2|3|4>
