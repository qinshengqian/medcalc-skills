---
name: BASDAI
description: Calculates the Bath Ankylosing Spondylitis Disease Activity Index (BASDAI) to quantify disease activity in patients with ankylosing spondylitis or axial spondyloarthritis based on patient-reported symptoms.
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
    description: Category of disease activity based on BASDAI score
---

# BASDAI (Bath Ankylosing Spondylitis Disease Activity Index)

## Description
The BASDAI is a validated patient-reported composite measure that quantifies disease activity in ankylosing spondylitis and axial spondyloarthritis. It consists of 6 questions rated on a 0-10 Numeric Rating Scale (NRS), covering fatigue, spinal pain, peripheral joint pain, enthesitis (tender areas), morning stiffness severity, and morning stiffness duration.

## Clinical Use Case
Used in rheumatology clinics to:
- Quantify current disease activity in patients with ankylosing spondylitis or axial SpA
- Guide treatment decisions (e.g., eligibility for biologic therapy per NICE/ASAS criteria: BASDAI ≥ 4)
- Monitor treatment response over time
- Support assessment for anti-TNF therapy eligibility (BASDAI ≥ 4 is a key criterion)

## Calculation Steps
1. **Collect 6 patient-reported scores** (all on 0-10 NRS scales):
   - **Q1**: "How would you describe the overall level of fatigue/tiredness you have experienced?"
   - **Q2**: "How would you describe the overall level of AS neck, back, or hip pain you have experienced?"
   - **Q3**: "How would you describe the overall level of pain/swelling in joints other than neck, back, or hips you have experienced?"
   - **Q4**: "How would you describe the overall level of discomfort you have had from any areas tender to touch or pressure?"
   - **Q5**: "How would you describe the overall level of morning stiffness you have experienced from the time you wake up?"
   - **Q6**: "How long does your morning stiffness last from the time you wake up?" (0 = none, 10 = 2 hours or more)
2. **Apply the formula**:
   BASDAI = 0.2 × [Q1 + Q2 + Q3 + Q4 + 0.5 × (Q5 + Q6)]
3. **Classify disease activity**:
   - BASDAI < 4: Low disease activity
   - BASDAI ≥ 4: High disease activity (potential candidate for biologic therapy)

## Interpretation
| BASDAI Score | Disease Activity Category |
|-------------|--------------------------|
| < 3         | Low disease activity     |
| 3 to < 4    | Moderate disease activity|
| 4 to < 6    | High disease activity    |
| ≥ 6         | Very high disease activity|

### Clinically Important Thresholds
- **BASDAI ≥ 4**: Considered active disease; key threshold for biologic therapy eligibility per NICE guidelines
- **BASDAI improvement ≥ 50%**: Clinically meaningful response

## Data Sources
- **Patient-reported scores**: Retrieved from `admission_record` (document_content, present_illness, physical_examination, chief_complaints) when structured PRO data is available
- **Morning stiffness duration**: Converted from clinical documentation (minutes/hours) to 0-10 NRS scale using linear mapping (0 min = 0, 120 min = 10)

## Important Notes
- The BASDAI is purely a patient-reported outcome measure and does not include laboratory or imaging data
- Morning stiffness severity (Q5) and duration (Q6) are averaged with equal weight (factor of 0.5 each)
- When structured patient-reported outcome data is not available, the script estimates scores from clinical documentation with appropriate caveats
- The BASDAI is complementary to the ASDAS, which includes objective inflammatory markers

## References
- Garrett S, Jenkinson T, Kennedy LG, Whitelock H, Gaisford P, Calin A. A new approach to defining disease status in ankylosing spondylitis: the Bath Ankylosing Spondylitis Disease Activity Index. J Rheumatol. 1994;21(12):2286-2291.
- Calin A, Garrett S, Whitelock H, et al. A new approach to defining disease status in ankylosing spondylitis: the Bath Ankylosing Spondylitis Disease Activity Index. J Rheumatol. 1994;21(12):2286-2291.
- Sieper J, Rudwaleit M, Baraliakos X, et al. The Assessment of SpondyloArthritis international Society (ASAS) handbook: a guide to assess spondyloarthritis. Ann Rheum Dis. 2009;68 Suppl 2:ii1-44.

## How to Run
bash
python BASDAI/scripts/main.py --patient_id <PATIENT_ID>