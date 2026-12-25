---
name: BASDAI - Bath Ankylosing Spondylitis Disease Activity Index
description: Calculates the BASDAI score to measure disease activity in patients with ankylosing spondylitis or axial spondyloarthritis using six patient-reported symptom domains.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR database
outputs:
  - name: basdai_score
    type: float
    description: The calculated BASDAI score (0-10)
  - name: disease_activity_category
    type: string
    description: Category of disease activity (inactive, active, severe)
---

# BASDAI - Bath Ankylosing Spondylitis Disease Activity Index

## Description
The BASDAI is a validated self-report questionnaire that measures disease activity in patients with ankylosing spondylitis or axial spondyloarthritis. It assesses six symptom domains on 0-10 numeric rating scales (NRS), weighted to produce a composite score from 0 to 10.

## Clinical Use Case
Used in rheumatology clinics to:
- Quantify current disease activity in patients with ankylosing spondylitis or axial SpA
- Determine eligibility for biologic therapy (commonly BASDAI ≥ 4 is required per ASAS/EULAR guidelines)
- Monitor treatment response over time
- Support clinical decision-making regarding treatment escalation

## Calculation Steps
1. **Collect patient-reported scores** (all on 0-10 NRS scales):
   - **Q1 (Fatigue)**: "How would you describe the overall level of fatigue/tiredness you have experienced?"
   - **Q2 (Spinal Pain)**: "How would you describe the overall level of AS neck, back, or hip pain you have had?"
   - **Q3 (Peripheral Pain)**: "How would you describe the overall level of pain/swelling in joints other than neck, back, or hips you have had?"
   - **Q4 (Enthesitis/Tenderness)**: "How would you describe the overall level of discomfort you have had from any areas tender to touch or pressure?"
   - **Q5 (Morning Stiffness Severity)**: "How would you describe the overall level of morning stiffness you have had from the time you wake up?"
   - **Q6 (Morning Stiffness Duration)**: "How long does your morning stiffness last from the time you wake up?" (0 = none, 10 = 2 or more hours)
2. **Apply the formula**:
   BASDAI = 0.2 × [Q1 + Q2 + Q3 + Q4 + (Q5 + Q6) / 2]
   - Questions 5 and 6 (both related to morning stiffness) are averaged to form one domain, resulting in 5 equally weighted domains
   - Maximum score = 0.2 × [10 + 10 + 10 + 10 + 10] = 10

## Interpretation
| BASDAI Score | Disease Activity Category |
|--------------|--------------------------|
| < 3          | Inactive / low disease activity |
| 3 to < 4     | Moderate disease activity |
| 4 to < 6     | Active / high disease activity |
| ≥ 6          | Severe disease activity |

### Clinically Important Improvement
- **BASDAI50**: ≥ 50% relative improvement from baseline
- **Absolute improvement**: decrease ≥ 2 points

### Treatment Threshold
- BASDAI ≥ 4 is commonly used as the threshold for initiating biologic therapy per ASAS/EULAR recommendations

## Data Sources
- **Patient-reported scores**: Retrieved from `examination_report` table (exam_findings containing structured 0-10 scales for fatigue, pain, tenderness, stiffness) and `admission_record` (present_illness, physical_examination, chief_complaints) for additional clinical context
- **Morning stiffness duration**: Converted from hours/minutes to 0-10 NRS (0 = none, 10 = ≥ 2 hours; linear mapping)

## Important Notes
- The BASDAI is a purely patient-reported outcome measure; clinician-reported findings should not replace patient self-assessment
- When structured PRO data is not available, the script provides estimates based on clinical documentation with appropriate caveats
- Morning stiffness duration must be converted to a 0-10 scale where 10 = 2 or more hours
- The BASDAI does not include an objective inflammatory marker (see ASDAS-CRP/ESR for that)

## References
- Garrett S, Jenkinson T, Kennedy LG, Whitelock H, Gaisford P, Calin A. A new approach to defining disease status in ankylosing spondylitis: the Bath Ankylosing Spondylitis Disease Activity Index. J Rheumatol. 1994;21(12):2286-2291.
- Calin A, Garrett S, Whitelock H, et al. A new approach to defining disease status in ankylosing spondylitis: the Bath Ankylosing Spondylitis Disease Activity Index. J Rheumatol. 1994;21(12):2286-2291.
- Sieper J, Rudwaleit M, Baraliakos X, et al. The Assessment of SpondyloArthritis international Society (ASAS) handbook: a guide to assess spondyloarthritis. Ann Rheum Dis. 2009;68 Suppl 2:ii1-44.
- Ward MM, Deodhar A, Akl EA, et al. American College of Rheumatology/Spondylitis Association of America/Spondyloarthritis Research and Treatment Network 2015 Recommendations for the Treatment of Ankylosing Spondylitis and Nonradiographic Axial Spondyloarthritis. Arthritis Rheumatol. 2016;68(2):282-298.

## How to Run
bash
python "BASDAI - Bath Ankylosing Spondylitis Disease Activity Index/scripts/main.py" --patient_id <PATIENT_ID>
