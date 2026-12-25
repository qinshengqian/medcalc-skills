---
name: Bipolar Spectrum Diagnostic Scale (BSDS)
description: A 20-question self-report screening instrument for bipolar spectrum disorders, consisting of a descriptive narrative with 19 symptom statements and one global fit-rating question. Supports both structured self-report data and clinical inference from EHR documentation.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: bsds_score
    type: integer
    description: Total BSDS score (0-26), or null if no data available
  - name: interpretation
    type: string
    description: Clinical interpretation of the BSDS score
  - name: narrative_endorsed_items
    type: list
    description: List of endorsed narrative item numbers (1-19)
  - name: narrative_score
    type: integer
    description: Number of narrative sentences endorsed (0-19)
  - name: global_fit_score
    type: integer
    description: Score from the global fit question (0, 3, 5, or 7)
  - name: bsds_score_range
    type: object
    description: Minimum and maximum possible scores given global fit uncertainty
---

# Bipolar Spectrum Diagnostic Scale (BSDS)

## Description
The BSDS, created by Ronald Pies and subsequently revised by Ghaemi et al., is a unique self-report screening instrument for bipolar spectrum disorders. Unlike traditional checklists, it presents a descriptive narrative story about individuals who experience drastic mood and energy shifts. The patient reads the narrative and endorses sentences that apply to them, then rates how well the overall story fits their experience.

## Clinical Use Case
- Screening for bipolar spectrum disorders, particularly milder variants (Bipolar II, Bipolar NOS)
- Useful when the MDQ is negative or equivocal but clinical suspicion for bipolarity remains
- Captures softer bipolar spectrum features that may not meet full DSM criteria
- Ideal for outpatient settings where subthreshold presentations are common
- When self-report data is unavailable, can derive clinician-informed estimates from EHR documentation

## Calculation Steps
1. **Patient reads the narrative**: A descriptive passage containing 19 positively valenced sentences describing bipolar spectrum symptoms (mood/energy shifts, low phases with depression/lethargy/suicidality, high phases with increased energy/irritability/risky behavior, etc.)
2. **Endorsement scoring**: Each of the 19 sentences the patient checks as applicable scores 1 point (range: 0-19)
3. **Global fit question (Question 20)**: The patient selects one of four options describing how well the narrative fits them:
   - "This story fits me very well, or almost perfectly" = 7 points
   - "This story fits me fairly well" = 5 points
   - "This story fits me somewhat, or in some ways" = 3 points
   - "This story doesn't describe me at all" = 0 points
4. **Total BSDS Score** = Sum of endorsed narrative items + Global fit score (range: 0-26)

## Interpretation
| Score Range | Interpretation |
|-------------|---------------|
| ≥ 19 | Highly likely bipolar spectrum disorder |
| 11–18 | Moderate probability of bipolar spectrum disorder |
| 6–10 | Low probability of bipolar spectrum disorder |
| ≤ 5 | Bipolar spectrum disorder unlikely |

**Important caveats:**
- The BSDS is a screening tool, NOT a diagnostic instrument
- It does not inherently meet full DSM-5 criteria for Bipolar and Related Disorders
- Good sensitivity for bipolar spectrum conditions (~76% for Bipolar I/II/NOS combined)
- Good specificity (~85% at standard threshold)
- Low positive predictive value at lower thresholds; better at ruling out than ruling in
- Requires patient self-report for validated scoring — clinical inference from EHR data is an approximation

## Data Sources
The script supports two modes:
1. **Structured self-report**: If BSDS administration data exists in the EHR (exam_item_name or exam_findings containing "BSDS" with endorsement data), it parses and scores directly
2. **Clinical inference**: When no structured BSDS data is found, the script derives item endorsements from clinical documentation (examination reports, admission records) using keyword matching with denial detection for sensitive items (suicidality, substance use)

## References
1. Ghaemi SN, Miller CJ, Berv DA, et al. Sensitivity and specificity of a new bipolar spectrum diagnostic scale. J Affect Disord. 2005;84(2):273-7.
2. Zimmerman M, Galione JN, Chelminski I, et al. Performance of the Bipolar Spectrum Diagnostic Scale in psychiatric outpatients. Bipolar Disord. 2010;12(5):528-38.
3. Lee D, Cha B, Park CS, et al. Usefulness of the combined application of the MDQ and BSDS. Compr Psychiatry. 2013;54(4):334-40.
4. Carvalho AF, Takwoingi Y, Sales PM, et al. Screening for bipolar spectrum disorders: A comprehensive meta-analysis. J Affect Disord. 2015;172:337-46.

## How to Run
bash
python "Bipolar Spectrum Diagnostic Scale/scripts/main.py" --patient_id <PATIENT_ID>


The script will:
1. Query the EHR database for structured BSDS self-report data
2. If found, parse and calculate the score directly
3. If not found, derive item endorsements from clinical documentation using keyword matching
4. Output the BSDS score, interpretation, and score range based on global fit uncertainty
5. Note that clinical inference scores should be confirmed by direct BSDS administration when feasible