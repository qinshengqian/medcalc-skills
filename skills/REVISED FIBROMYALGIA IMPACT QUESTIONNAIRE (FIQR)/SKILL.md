---
name: REVISED FIBROMYALGIA IMPACT QUESTIONNAIRE (FIQR)
description: Calculates the FIQR total and domain scores (Function, Overall Impact, Symptoms) based on patient-reported 0-10 ratings extracted from the EHR admission record.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier used to query the EHR database
outputs:
  - name: function_domain_score
    type: float
    description: Function domain score (0-100), calculated as mean of 9 function items × 10
  - name: overall_impact_domain_score
    type: float
    description: Overall Impact domain score (0-100), calculated as mean of 2 overall impact items × 10
  - name: symptom_domain_score
    type: float
    description: Symptom domain score (0-100), calculated as mean of 10 symptom items × 10
  - name: total_fiqr_score
    type: float
    description: Total FIQR score (0-100), calculated as mean of the three domain scores
---

# REVISED FIBROMYALGIA IMPACT QUESTIONNAIRE (FIQR)

## Description
The Revised Fibromyalgia Impact Questionnaire (FIQR) is a validated 21-item self-report instrument that evaluates the functional status and severity of symptoms in fibromyalgia patients over the past 7 days. It replaces the original FIQ with improved psychometric properties, simplified scoring, and additional symptom domains (memory, tenderness, balance, environmental sensitivity).

## Clinical Use Case
Used in rheumatology and pain clinics to:
- Assess baseline fibromyalgia severity
- Monitor treatment response over time
- Discriminate fibromyalgia from other rheumatic conditions (RA, SLE, MDD)
- Evaluate the functional impact of centralized pain in patients with overlapping inflammatory conditions (e.g., axial SpA)

## Calculation Steps

### Step 1: Identify the 21 FIQR Items
Extract patient-reported 0-10 ratings from the admission record's `document_content` field. The extraction uses four strategies in order of priority:

1. **Numeric extraction**: Ratings in the format "X of 10", "X to Y of 10" (averaged), or "label: N"
2. **Qualitative extraction**: Descriptive terms mapped to approximate scores:
   - none/absent/denies → 0, minimal → 1, mild → 2.5, present/noted/reported → 5,
   - moderate → 5, moderately severe → 6.5, severe → 8, very severe → 9, extreme → 10
3. **Functional limitation indicators**: Keywords like "limitation", "interfere", "difficulty", "trouble", "problem", "impairment", "unable" → 5 (moderate)
4. **Clinical narrative extraction** (fallback): When the above strategies don't find values, extracts FIQR-relevant scores from common clinical note patterns:
   - Chronic pain mentions → pain score 5-7 based on chronicity
   - "Positive for fatigue" → energy score 6
   - Morning stiffness duration: ≥60 min → 8, 30-59 min → 6, <30 min → 3
   - "Sleep disturbance" → sleep score 6
   - Tenderness/enthesitis on exam → tenderness score 5-6
   - Balance impairment/fall risk → balance score 6-7
   - Limited cervical ROM → difficulty with hair grooming (6) and prolonged sitting (5)
   - Decreased flexion → difficulty with bending tasks (6-7)
   - Needs hands to stand → difficulty with stairs (7) and lifting (6)
   - Supervision during transfers → increased functional difficulty (7)
   - Long disease duration (>20 years) → moderate overall impact (4-5)

**Domain 1 – Function (9 items):**
1. Brush or comb your hair
2. Walk continuously for 20 minutes
3. Prepare a homemade meal
4. Vacuum, scrub, or sweep floors
5. Lift and carry a bag full of groceries
6. Climb one flight of stairs
7. Change bedsheets
8. Sit in a chair for 45 minutes
9. Shop for groceries

**Domain 2 – Overall Impact (2 items):**
10. Fibromyalgia prevented me from accomplishing goals for the week
11. I was completely overwhelmed by my fibromyalgia symptoms

**Domain 3 – Symptoms (10 items):**
12. Pain
13. Energy (fatigue)
14. Stiffness
15. Sleep quality
16. Depression
17. Memory problems
18. Anxiety
19. Tenderness to touch
20. Balance problems
21. Sensitivity to loud noises, bright lights, odors, and cold

### Step 2: Calculate Domain Scores
- **Function domain score** = (sum of available function items / count of available items) × 10 → range 0–100
- **Overall Impact domain score** = (sum of available impact items / count of available items) × 10 → range 0–100
- **Symptom domain score** = (sum of available symptom items / count of available items) × 10 → range 0–100

Note: Only items with extracted values are included in the mean calculation. Missing items are excluded.

### Step 3: Calculate Total FIQR Score
- **Total FIQR** = (Function domain score + Overall Impact domain score + Symptom domain score) / 3 → range 0–100

## Interpretation
| FIQR Total Score | Severity |
|------------------|----------|
| 0–20 | Mild |
| 21–40 | Moderate |
| 41–60 | Severe |
| 61–80 | Very Severe |
| 81–100 | Extreme |

A change of ≥14% (or ≥8 points) is considered clinically meaningful.

## References
- Bennett RM, Friend R, Jones KD, et al. The Revised Fibromyalgia Impact Questionnaire (FIQR): validation and psychometric properties. *Arthritis Res Ther*. 2009;11(5):415. doi:10.1186/ar2830

## How to Run
bash
python "REVISED FIBROMYALGIA IMPACT QUESTIONNAIRE (FIQR)/scripts/main.py" --patient_id <PATIENT_ID>
