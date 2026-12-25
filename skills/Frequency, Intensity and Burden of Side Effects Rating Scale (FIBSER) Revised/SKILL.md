---
name: Frequency, Intensity and Burden of Side Effects Rating Scale (FIBSER) Revised
description: A 3-item self-report scale assessing the frequency, intensity, and burden of medication side effects over the past week, originally developed for antidepressant treatment monitoring.
inputs:
  - name: frequency
    type: integer
    description: >
      Item 1 - How much of the time side effects were experienced in the past week.
      0=None of the time, 1=A little of the time, 2=Most of the time, 3=All of the time
  - name: intensity
    type: integer
    description: >
      Item 2 - How severe the side effects were in the past week.
      0=None, 1=Mild, 2=Moderate, 3=Severe
  - name: burden
    type: integer
    description: >
      Item 3 - How much side effects interfered with day-to-day activities in the past week.
      0=Not at all, 1=A little, 2=Quite a bit, 3=Very much
outputs:
  - name: frequency_score
    type: integer
    description: Score for Item 1 (Frequency), range 0-3
  - name: intensity_score
    type: integer
    description: Score for Item 2 (Intensity), range 0-3
  - name: burden_score
    type: integer
    description: Score for Item 3 (Burden), range 0-3
  - name: total_score
    type: integer
    description: Sum of all three items, range 0-9
---

# Frequency, Intensity and Burden of Side Effects Rating Scale (FIBSER) Revised

## Description
The FIBSER (Frequency, Intensity, Burden of Side Effects Rating) scale was designed by Dr. Stephen Wisniewski for use in the U.S. STAR*D effectiveness study. It is a 3-item self-report instrument that quantifies side effects from medication treatment. The revised version (by Dr. Lam) is adapted for clinical settings.

Each item is scored from 0 to 3:
- **Item 1 (Frequency):** IN THE PAST WEEK, how much of the time did you experience side effects caused by medications?
  - 0 = None of the time
  - 1 = A little of the time
  - 2 = Most of the time
  - 3 = All of the time

- **Item 2 (Intensity):** IN THE PAST WEEK, how severe were the side effects from your medications?
  - 0 = None
  - 1 = Mild
  - 2 = Moderate
  - 3 = Severe

- **Item 3 (Burden):** IN THE PAST WEEK, how much have the side effects interfered with your day-to-day activities?
  - 0 = Not at all
  - 1 = A little
  - 2 = Quite a bit
  - 3 = Very much

## Clinical Use Case
The FIBSER is used in measurement-based care to systematically assess and track the burden of medication side effects. It is particularly useful when:
- Patients are on multiple medications with overlapping side effect profiles
- Clinicians need to prioritize which adverse effects require urgent intervention
- Monitoring side effect trends over time during medication adjustments
- Evaluating the overall tolerability of a pharmacotherapy regimen

## Calculation Steps
1. Obtain patient self-report ratings for each of the 3 items (Frequency, Intensity, Burden)
2. If self-report is unavailable, estimate scores from clinical documentation using:
   - Symptom persistence and pattern for Frequency
   - Documented severity descriptors (e.g., "mild," "moderate," "severe") for Intensity
   - Impact on daily functioning and clinician-noted distress for Burden
3. Sum the three item scores to derive the Total Score (range 0-9)

## Interpretation
- **Total Score 0:** No side effect burden
- **Total Score 1-3:** Mild side effect burden — monitor and consider supportive measures
- **Total Score 4-6:** Moderate side effect burden — medication review and dose adjustment likely needed
- **Total Score 7-9:** Severe side effect burden — urgent medication modification warranted; consider discontinuation or significant dose reduction

Special attention should be given to Item 3 (Burden), as it most directly reflects functional impairment and should guide clinical prioritization.

## References
- Wisniewski SR, Rush AJ, Balasubramani GK, Trivedi MH, Nierenberg AA, STARD Investigators. Self-rated global measure of the frequency, intensity, and burden of side effects. J Psychiatr Pract. 2006;12(2):71-79.
- Lam RW, et al. Revision of FIBSER for clinical settings.

## How to Run
bash
python "Frequency, Intensity and Burden of Side Effects Rating Scale (FIBSER) Revised/scripts/main.py" --patient_id <PATIENT_ID>
