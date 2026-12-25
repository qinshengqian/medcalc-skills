---
name: Ulcerative Colitis Endoscopic Index of Severity (UCEIS)
description: Assesses the endoscopic severity of ulcerative colitis based on three descriptors: vascular pattern, bleeding, and erosions/ulcers.
inputs:
  - name: vascular_pattern
    type: string
    description: "Vascular pattern descriptor: Normal (0), Patchy obliteration (1), Obliterated (2)"
  - name: bleeding
    type: string
    description: "Bleeding descriptor: None (0), Mucosal (1), Luminal mild (2), Luminal moderate or severe (3)"
  - name: erosions_ulcers
    type: string
    description: "Erosions and ulcers descriptor: None (0), Erosions (1), Superficial ulcer (2), Deep ulcer (3)"
outputs:
  - name: uceis_score
    type: integer
    description: "Total UCEIS score ranging from 0 to 8, where higher scores indicate more severe endoscopic disease"
---

# Ulcerative Colitis Endoscopic Index of Severity (UCEIS)

## Description
The UCEIS is a validated endoscopic scoring system for ulcerative colitis that assesses mucosal severity based on three core descriptors observed during endoscopy: vascular pattern, bleeding, and erosions/ulcers. The total score ranges from 0 to 8.

## Clinical Use Case
- Used to objectively quantify endoscopic severity of UC at baseline and track mucosal response to therapy
- Particularly valuable in acute severe colitis to establish baseline severity before IV steroid therapy and at day 3 reassessment
- Helps guide decisions on therapy intensification or early escalation to biologic/surgical options

## Calculation Steps
1. Score **Vascular Pattern**: Normal = 0, Patchy obliteration = 1, Obliterated = 2
2. Score **Bleeding**: None = 0, Mucosal = 1, Luminal mild = 2, Luminal moderate or severe = 3
3. Score **Erosions and Ulcers**: None = 0, Erosions = 1, Superficial ulcer = 2, Deep ulcer = 3
4. Sum the three subscores to obtain the total UCEIS score (range 0–8)

## Interpretation
| UCEIS Score | Severity |
|-------------|----------|
| 0           | Remission (normal mucosa) |
| 1–3         | Mild to moderate disease |
| 4–5         | Moderate to severe disease |
| 6–8         | Severe disease |

- UCEIS ≥6: Associated with high probability of mesalazine treatment failure (Chen et al., 2021)
- UCEIS ≥7: Predictive of colectomy within median 5 months (Di Ruscio et al., 2021)
- UCEIS ≤3: May define clinical remission in UC patients on vedolizumab (Yan et al., 2023)
- UCEIS ≥4: May indicate need for therapeutic escalation

## References
- Travis SPL et al. Developing an instrument to assess the endoscopic severity of ulcerative colitis: the UCEIS. Gut. 2012;61(4):535-542.
- Travis SPL et al. Reliability and initial validation of the UCEIS. Gut. 2013;62(10):1430-1436.
- Chen H et al. (2021) Use of UCEIS to predict mesalazine treatment outcome.
- Di Ruscio M et al. (2021) UCEIS as predictor of colectomy.
- Yan X et al. (2023) UCEIS remission cutoff in vedolizumab-treated patients.

## How to Run
bash
python "Ulcerative Colitis Endoscopic Index of Severity (UCEIS)/scripts/main.py" --patient_id <PATIENT_ID>

The script will automatically retrieve the endoscopy report from the EHR database, parse the findings to assign subscores, and output the total UCEIS score.