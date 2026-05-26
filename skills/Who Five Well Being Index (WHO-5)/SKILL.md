---
name: Who Five Well Being Index (WHO-5)
description: >
  A 5-item self-report measure of positive psychological well-being over the past 2 weeks.
  Each item is scored 0–5; raw total 0–25 is converted to a percentage (×4).
  A score ≤50% indicates poor well-being and warrants further assessment for depression.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR
outputs:
  - name: items
    type: object
    description: Individual item scores (cheerful, calm, active, rested, interested) each 0-5
  - name: raw_score
    type: integer
    description: Raw WHO-5 total score (0–25)
  - name: percentage
    type: integer
    description: WHO-5 percentage score (0–100), calculated as raw × 4
  - name: interpretation
    type: string
    description: Clinical interpretation of the WHO-5 score
  - name: cutoff_50_flag
    type: boolean
    description: True if percentage ≤50 (poor well-being, further assessment indicated)
  - name: cutoff_28_flag
    type: boolean
    description: True if percentage ≤28 (consistent with significant depression)
---

# WHO-5 Well-Being Index

## Description
The WHO-5 Well-Being Index is a short, self-reported measure of current psychological well-being developed by the World Health Organization. It consists of five positively worded items rated on a 6-point Likert scale (0 = at no time, 5 = all of the time) relating to the past two weeks.

## Clinical Use Case
The WHO-5 is used as:
- A screening tool for depression (score ≤50% warrants further assessment)
- A measure of positive well-being to complement symptom-focused scales
- A treatment outcome measure to track recovery beyond symptom reduction
- A baseline assessment at the start of treatment

## The Five Items
1. **Cheerful**: I have felt cheerful and in good spirits
2. **Calm**: I have felt calm and relaxed
3. **Active**: I have felt active and vigorous
4. **Rested**: I woke up feeling fresh and rested
5. **Interested**: My daily life has been filled with things that interest me

## Scoring
- Each item: 0 (at no time) to 5 (all of the time)
- Raw score: Sum of all 5 items (range 0–25)
- Percentage score: Raw score × 4 (range 0–100)

## Interpretation
| Score Range | Interpretation |
|-------------|----------------|
| 0–25%       | Very poor well-being; high likelihood of depression |
| 26–50%      | Poor well-being; further depression screening indicated |
| 51–75%      | Moderate well-being; monitor and reassess |
| 76–100%     | Good well-being |

A score ≤50% is the accepted cut-off for screening for depression, and a score ≤28% is indicative of significant depression.

## How to Run
bash
python "Who Five Well Being Index (WHO-5)/scripts/main.py" --patient_id <PATIENT_ID>


## References
- World Health Organization. (1998). WHO-5 Well-Being Index. WHO Regional Office for Europe.
- Bech P. (2004). Measuring the dimension of psychological general well-being by the WHO-5. Quality of Life Newsletter, 32, 15–16.
- Topp CW, Østergaard SD, Søndergaard S, Bech P. (2015). The WHO-5 Well-Being Index: a systematic review of the literature. Psychotherapy and Psychosomatics, 84(3), 167–176.
