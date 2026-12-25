---
name: Immune-Related Adverse Events for Lung Toxicity - Pneumonitis
description: Grades severity of pneumonitis secondary to immune checkpoint inhibitor therapy using CTCAE v5.0 criteria as adapted by ASCO/NCCN guidelines.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR database
outputs:
  - name: grade
    type: integer
    description: CTCAE grade of immune-related pneumonitis (1, 2, 3, or 4)
  - name: grade_description
    type: string
    description: Description of the grade and its clinical implications
---

# Immune-Related Adverse Events for Lung Toxicity - Pneumonitis

## Description
This calculator grades the severity of pneumonitis secondary to immune checkpoint inhibitor (ICPi) therapy based on CTCAE v5.0 criteria as adapted by ASCO guidelines (Brahmer 2018) and NCCN guidelines. It uses symptom status, imaging findings (lobe involvement and parenchymal extent), oxygen requirements, hospitalization status, and functional impact to determine the appropriate grade.

## Clinical Use Case
Use in adult patients who develop respiratory symptoms or imaging findings consistent with pneumonitis while on treatment with immune checkpoint inhibitors (anti-PD-1, anti-PD-L1, anti-CTLA-4). This helps guide management decisions regarding immunotherapy continuation, steroid dosing, need for bronchoscopy, and consideration of additional immunosuppressive agents.

## Calculation Steps

### Step 1: Determine Symptom Status
- Retrieve the admission record (chief_complaints, present_illness, physical_examination) from admission_record.
- Assess for respiratory symptoms: dyspnea, cough, shortness of breath, hypoxia.
- Classify as: asymptomatic, symptomatic (dyspnea on exertion, dry cough), severe symptoms (dyspnea at rest, significant hypoxemia), or life-threatening respiratory compromise.

### Step 2: Assess Imaging Findings from CT Chest
- Retrieve CT chest examination reports from examination_report.
- Parse exam_findings and exam_conclusion for:
  - Number of lobes involved (one lobe vs more than one lobe vs all lobes)
  - Percentage of lung parenchyma affected (<25%, 25-50%, >50%)
  - Pattern of involvement (ground-glass opacities, consolidation, etc.)

### Step 3: Assess Oxygen and Hospitalization Status
- Review vital_signs for respiratory rate and available oxygen data.
- Review clinical text for supplemental oxygen requirement.
- Determine if hospitalization is required or if patient is already hospitalized.

### Step 4: Assess Functional Impact
- Determine if symptoms limit instrumental ADL or self-care ADL.

### Step 5: Apply CTCAE/ASCO Grading for Immune-Related Pneumonitis
- **Grade 1**: Asymptomatic; confined to one lobe or <25% of lung parenchyma; clinical or diagnostic observations only
- **Grade 2**: Symptomatic; involves more than one lobe or 25-50% of lung parenchyma; medical intervention indicated; limiting instrumental ADL
- **Grade 3**: Severe symptoms; hospitalization required; involves all lung lobes or >50% of lung parenchyma; limiting self-care ADL; oxygen indicated
- **Grade 4**: Life-threatening respiratory compromise; urgent intervention indicated (intubation)
- **Grade 5**: Death

### Step 6: Override Rules
- If intubation or mechanical ventilation required → Grade 4
- If oxygen supplementation indicated with severe symptoms → minimum Grade 3
- If hospitalized for pneumonitis → minimum Grade 3
- If symptomatic with >1 lobe or 25-50% involvement → Grade 2
- If asymptomatic with imaging findings only → Grade 1

## Interpretation

| Grade | Description | Management |
|-------|-------------|------------|
| Grade 1 | Asymptomatic; one lobe or <25% parenchyma | Hold ICPi if radiologic progression; repeat CT in 3-4 weeks; monitor weekly with H&P, pulse oximetry; may resume ICPi if improved/resolved |
| Grade 2 | Symptomatic; >1 lobe or 25-50% parenchyma; limiting instrumental ADL | Hold ICPi until resolution to ≤Grade 1; prednisone 1-2 mg/kg/day with taper over 4-6 weeks; consider bronchoscopy with BAL; monitor every 3 days; if no improvement in 48-72h, treat as Grade 3 |
| Grade 3 | Severe symptoms; all lobes or >50% parenchyma; hospitalization; oxygen indicated; limiting self-care ADL | Permanently discontinue ICPi; IV methylprednisolone 1-2 mg/kg/day; if no improvement after 48h, add infliximab 5 mg/kg or mycophenolate mofetil or IVIG; pulmonary and ID consult; bronchoscopy with BAL |
| Grade 4 | Life-threatening respiratory compromise; intubation required | Permanently discontinue ICPi; IV methylprednisolone 2 mg/kg/day; add infliximab or mycophenolate or IVIG; ICU care; bronchoscopy with BAL ± transbronchial biopsy |

## Important Considerations
- Pneumonitis is a potentially fatal irAE; early recognition and grading are critical.
- Infectious etiologies must be ruled out (sputum culture, blood culture, urine culture, nasal swab for Grade 2+).
- Biopsy is generally unnecessary when the clinical picture is consistent, but may help rule out lymphangitic tumor spread or infection.
- Prolonged corticosteroid use (>12 weeks) may warrant prophylactic antifungals per institutional guidelines.
- Pneumonitis can co-occur with other immune-related adverse events (colitis, hepatitis, nephritis, endocrinopathies).
- Multi-organ irAE involvement complicates management and increases risk of high-dose immunosuppression.

## References
- Brahmer JR, et al. Management of Immune-Related Adverse Events in Patients Treated With Immune Checkpoint Blockade Therapy: ASCO Guideline. J Clin Oncol. 2018;36(17):1714-1768.
- Schneider BJ, et al. Management of Immune-Related Adverse Events in Patients Treated With Immune Checkpoint Inhibitor Therapy: NCCN Guidelines. J Natl Compr Canc Netw. 2023.
- CTCAE v5.0, National Cancer Institute.
- MDCalc: Immune-Related Adverse Events for Lung Toxicity - Pneumonitis. https://www.mdcalc.com/calc/10383/immune-related-adverse-events-lung-toxicity-pneumonitis

## How to Run
bash
python "Immune-Related Adverse Events for Lung Toxicity - Pneumonitis/scripts/main.py" --patient_id <PATIENT_ID>