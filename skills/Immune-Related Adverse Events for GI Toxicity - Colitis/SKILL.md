---
name: Immune-Related Adverse Events for GI Toxicity - Colitis
description: Grades severity of immune-related colitis/diarrhea secondary to immune checkpoint inhibitor or immune effector cell therapy using CTCAE v5.0 criteria as adapted by ASCO/NCCN guidelines.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR database
outputs:
  - name: grade
    type: integer
    description: CTCAE grade of immune-related colitis (1, 2, 3, or 4)
  - name: grade_description
    type: string
    description: Description of the grade and its clinical implications
---

# Immune-Related Adverse Events for GI Toxicity - Colitis

## Description
This calculator grades the severity of colitis/diarrhea secondary to immune checkpoint inhibitor (ICPi) or immune effector cell therapy based on CTCAE v5.0 criteria as adapted by ASCO guidelines (Brahmer 2018) and NCCN guidelines. It uses stool frequency above baseline, presence of blood in stool, abdominal pain severity, incontinence, and hemodynamic status to determine the appropriate grade.

## Clinical Use Case
Use in adult patients who develop diarrhea and/or colitis symptoms while on treatment with immune checkpoint inhibitors (anti-PD-1, anti-PD-L1, anti-CTLA-4) or after immune effector cell therapy (CAR T-cell therapy). This helps guide management decisions regarding immunotherapy continuation, steroid dosing, need for endoscopy, and consideration of infliximab or vedolizumab.

## Calculation Steps

### Step 1: Determine Stool Frequency Above Baseline
- Retrieve the most recent defecate_frequency from vital_signs.
- Establish baseline stool frequency (typically from admission history or patient report).
- Calculate the increase: current stools/day − baseline stools/day.

### Step 2: Assess Additional Clinical Features
- **Blood in stool**: Presence of hematochezia or melena
- **Abdominal pain**: None, mild-moderate, or severe with peritoneal signs
- **Incontinence**: Fecal incontinence present or absent
- **Hemodynamic status**: Signs of hemodynamic collapse (hypotension, tachycardia unresponsive to fluids)
- **Impact on ADLs**: Limiting instrumental ADLs or self-care ADLs

### Step 3: Apply CTCAE/ASCO Grading for Immune-Related Colitis
- **Grade 1**: <4 stools/day above baseline; asymptomatic or mild symptoms
- **Grade 2**: 4-6 stools/day above baseline; abdominal pain; blood in stool without hemodynamic changes; limiting instrumental ADL
- **Grade 3**: ≥7 stools/day above baseline; incontinence; hemodynamic collapse; hospitalization indicated; limiting self-care ADL
- **Grade 4**: Life-threatening consequences (e.g., bowel perforation, ischemia, necrosis); urgent intervention indicated
- **Grade 5**: Death

### Step 4: Override Rules
- If hemodynamic collapse is present → minimum Grade 3
- If peritoneal signs or suspected perforation → minimum Grade 3, likely Grade 4
- If blood in stool with hemodynamic changes → Grade 3

## Interpretation

| Grade | Description | Management |
|-------|-------------|------------|
| Grade 1 | <4 stools/day above baseline | Continue ICPi with close monitoring; symptomatic treatment (loperamide); consider stool studies |
| Grade 2 | 4-6 stools/day above baseline; abdominal pain; blood in stool without hemodynamic compromise | Hold ICPi; start prednisone 1 mg/kg/day; consider GI consult and endoscopy; resume ICPi when symptoms resolve to ≤Grade 1 |
| Grade 3 | ≥7 stools/day; incontinence; hemodynamic compromise; limiting self-care ADL | Hold ICPi; start IV methylprednisolone 1-2 mg/kg/day; GI consult and endoscopy; if no improvement in 48-72h, consider infliximab (if no perforation/sepsis) or vedolizumab; permanent ICPi discontinuation if recurrent |
| Grade 4 | Life-threatening; perforation; ischemia; necrosis | Hold ICPi permanently; IV methylprednisolone 2 mg/kg/day; surgical consult; infliximab contraindicated if perforation; consider vedolizumab |

## Important Considerations
- Immune-related colitis is more common with anti-CTLA-4 agents but can occur with anti-PD-1/PD-L1 agents.
- Infectious colitis (C. difficile, CMV) must be ruled out before attributing to immune-related toxicity.
- Endoscopy with biopsy is recommended for Grade 2+ to confirm diagnosis and rule out infection.
- Infliximab is contraindicated if there is concern for bowel perforation or sepsis.
- Vedolizumab is an alternative for refractory colitis when infliximab is contraindicated.
- Colitis can co-occur with other immune-related adverse events (hepatitis, pneumonitis, etc.).

## References
- Brahmer JR, et al. Management of Immune-Related Adverse Events in Patients Treated With Immune Checkpoint Blockade Therapy: ASCO Guideline. J Clin Oncol. 2018;36(17):1714-1768.
- Schneider BJ, et al. Management of Immune-Related Adverse Events in Patients Treated With Immune Checkpoint Inhibitor Therapy: NCCN Guidelines. J Natl Compr Canc Netw. 2023.
- CTCAE v5.0, National Cancer Institute.
- Lee DW, et al. ASTCT Consensus Grading for Cytokine Release Syndrome and Neurologic Toxicity. Blood Adv. 2019;3(2):87-97.

## How to Run
bash
python "Immune-Related Adverse Events for GI Toxicity - Colitis/scripts/main.py" --patient_id <PATIENT_ID>
