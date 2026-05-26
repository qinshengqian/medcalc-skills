---
name: Epworth Sleepiness Scale
description: Quantifies daytime sleepiness based on self-reported likelihood of dozing in 8 everyday situations. Used to screen for excessive daytime sleepiness, commonly in the context of suspected sleep apnea.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: epworth_score
    type: integer
    description: Total Epworth Sleepiness Scale score (0-24)
  - name: interpretation
    type: string
    description: Clinical interpretation of the score
---

# Epworth Sleepiness Scale

## Description
The Epworth Sleepiness Scale (ESS) is a self-administered questionnaire that quantifies a person's general level of daytime sleepiness. It asks the respondent to rate their likelihood of dozing off (from 0 = no chance to 3 = high chance) in 8 everyday situations:

1. Sitting and reading
2. Watching TV
3. Sitting inactive in a public place (e.g., a meeting or theater)
4. As a passenger in a car for an hour without a break
5. Lying down to rest in the afternoon when circumstances permit
6. Sitting and talking to someone
7. Sitting quietly after lunch without alcohol
8. In a car, while stopped for a few minutes in traffic

## Clinical Use Case
The ESS is widely used in sleep medicine to screen for excessive daytime sleepiness, particularly in patients with suspected obstructive sleep apnea (OSA), narcolepsy, or other sleep disorders. It helps clinicians gauge the severity of sleepiness and monitor response to treatment.

## Calculation Steps
1. Query the examination_report table for sleep evaluation records containing Epworth/ESS data for the given patient.
2. Parse the qualitative dozing descriptions (none, slight, moderate, high) for each of the 8 situations.
3. Convert qualitative descriptions to numerical scores:
   - none → 0
   - slight → 1
   - moderate → 2
   - high → 3
4. Sum the 8 individual scores to obtain the total ESS score (range 0–24).

## Interpretation
- 0–7: Normal daytime sleepiness
- 8–9: Borderline/mild excessive daytime sleepiness
- 10–15: Moderate excessive daytime sleepiness
- 16–24: Severe excessive daytime sleepiness

A score ≥ 10 generally warrants further evaluation for sleep disorders such as obstructive sleep apnea.

## How to Run
bash
python scripts/main.py --patient_id <PATIENT_ID>


## References
- Johns MW. A new method for measuring daytime sleepiness: the Epworth Sleepiness Scale. Sleep. 1991;14(6):540-545.
- Johns MW. Reliability and factor analysis of the Epworth Sleepiness Scale. Sleep. 1992;15(4):376-381.