---
name: Ankylosing Spondylitis Disease Activity Score with CRP (ASDAS-CRP)
description: Calculates the ASDAS-CRP to quantify disease activity in patients with ankylosing spondylitis or axial spondyloarthritis using patient-reported symptoms and CRP.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: asdas_crp
    type: float
    description: The calculated ASDAS-CRP score
  - name: disease_activity_category
    type: string
    description: Category of disease activity (inactive, moderate, high, very high)
---

# Ankylosing Spondylitis Disease Activity Score with CRP (ASDAS-CRP)

## Description
The ASDAS-CRP is a composite disease activity score endorsed by the Assessment of SpondyloArthritis international Society (ASAS). It combines patient-reported symptom measures with an objective inflammatory marker (CRP) to provide a more comprehensive and validated assessment of disease activity in axial spondyloarthritis than patient-reported measures alone.

## Clinical Use Case
Used in rheumatology clinics to:
- Quantify current disease activity in patients with ankylosing spondylitis or axial SpA
- Guide treatment decisions (e.g., initiation or escalation of biologic therapy)
- Monitor treatment response over time
- Determine eligibility for TNF inhibitor or IL-17 inhibitor therapy per ASAS/EULAR recommendations

## Calculation Steps
1. **Obtain CRP** from laboratory results (in mg/L)
2. **Collect patient-reported scores** (all on 0-10 NRS scales):
   - **Back Pain**: "How would you describe the overall level of AS neck, back, or hip pain you have had?"
   - **Duration of Morning Stiffness**: "How would you describe the overall level of morning stiffness you have had from the time you wake up?"
   - **Patient Global Assessment**: "How active was your spondylitis, on average, during the last week?"
   - **Peripheral Pain/Swelling**: "How would you describe the overall level of pain/swelling in joints other than neck, back, or hips you have had?"
3. **Apply the formula**:
   ASDAS-CRP = 0.12 × Back Pain + 0.06 × Duration of Morning Stiffness + 0.11 × Patient Global + 0.07 × Peripheral Pain/Swelling + 0.58 × ln(CRP + 1)
   where CRP is in mg/L

## Interpretation
| ASDAS-CRP Score | Disease Activity Category |
|-----------------|--------------------------|
| < 1.3           | Inactive disease         |
| ≥ 1.3 and < 2.1 | Moderate disease activity |
| ≥ 2.1 and < 3.5 | High disease activity    |
| ≥ 3.5           | Very high disease activity |

### Clinically Important Improvement
- **ASDAS minor improvement**: decrease ≥ 1.1
- **ASDAS major improvement**: decrease ≥ 2.0

## Data Sources
- **CRP**: Retrieved from `laboratory_result` table (test_item_name containing 'C-reactive protein' or 'CRP')
- **Patient-reported scores**: Estimated from clinical context in `admission_record` (present_illness, physical_examination, chief_complaints) and `examination_report` findings when structured PRO data is unavailable

## Important Notes
- The CRP-based ASDAS is the preferred version over ASDAS-ESR due to better discriminative ability
- CRP must be in mg/L; if CRP is below detection limit, use the detection limit value
- Patient-reported scores should ideally be collected using standardized questionnaires at the point of care
- When patient-reported outcome data is not available in structured form, the script provides estimates based on clinical documentation with appropriate caveats

## References
- Lukas C, Landewé R, Sieper J, et al. Development of an ASAS-endorsed disease activity score (ASDAS) in patients with ankylosing spondylitis. Ann Rheum Dis. 2009;68(1):18-24.
- Sieper J, Rudwaleit M, Baraliakos X, et al. The Assessment of SpondyloArthritis international Society (ASAS) handbook: a guide to assess spondyloarthritis. Ann Rheum Dis. 2009;68 Suppl 2:ii1-44.
- Ward MM, Deodhar A, Akl EA, et al. American College of Rheumatology/Spondylitis Association of America/Spondyloarthritis Research and Treatment Network 2015 Recommendations for the Treatment of Ankylosing Spondylitis and Nonradiographic Axial Spondyloarthritis. Arthritis Rheumatol. 2016;68(2):282-298.

## How to Run
bash
python "Ankylosing Spondylitis Disease Activity Score with CRP (ASDAS-CRP)/scripts/main.py" --patient_id <PATIENT_ID>

