---
name: Immune-Related Adverse Events for Endocrine Toxicities - Hypothyroidism
description: Grades severity of hypothyroidism secondary to immune checkpoint inhibitor therapy using CTCAE criteria.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier in the EHR database
outputs:
  - name: grade
    type: integer
    description: CTCAE grade of hypothyroidism (1, 2, 3, or 4)
  - name: grade_description
    type: string
    description: Description of the grade and its clinical implications
---

# Immune-Related Adverse Events for Endocrine Toxicities - Hypothyroidism

## Description
This calculator grades the severity of hypothyroidism secondary to immune checkpoint inhibitor (ICPi) therapy based on CTCAE v5.0 criteria as adapted by ASCO guidelines (Brahmer 2018). It uses TSH levels, free T4 levels, and symptom severity to determine the appropriate grade.

## Clinical Use Case
Use in adult patients with symptoms of hypothyroidism and/or abnormalities of TSH or free thyroxine level that developed while on treatment with immune checkpoint inhibitors. This helps guide management decisions regarding immunotherapy continuation, thyroid hormone replacement, and specialist consultation.

## Calculation Steps

### Step 1: Obtain Thyroid Function Tests
- Retrieve the most recent TSH and free T4 values from the laboratory results.
- Note the reference ranges (TSH normal: typically 0.4-4.0 mIU/L; Free T4 normal: typically 0.8-1.8 ng/dL).

### Step 2: Assess Symptoms
- Asymptomatic: No symptoms attributable to hypothyroidism
- Moderate symptoms: Fatigue, weight gain, cold intolerance, constipation, dry skin, etc., but able to perform activities of daily living (ADLs)
- Severe symptoms: Symptoms that are medically significant or life-threatening, inability to perform ADLs, signs of myxedema (bradycardia, hypothermia)

### Step 3: Apply CTCAE Grading
- **Grade 1**: TSH <10 mIU/L AND asymptomatic
- **Grade 2**: Moderate symptoms; able to perform ADLs; TSH persistently >10 mIU/L
- **Grade 3**: Severe symptoms; medically significant; unable to perform ADLs
- **Grade 4**: Life-threatening consequences; myxedema coma

## Interpretation

| Grade | Description | Management |
|-------|-------------|------------|
| Grade 1 | Asymptomatic, TSH <10 mIU/L | Continue ICPi with close monitoring of TSH and free T4 |
| Grade 2 | Moderate symptoms and/or TSH persistently >10 mIU/L | May hold ICPi; consider endocrinology consult; consider thyroid hormone replacement |
| Grade 3 | Severe symptoms, unable to perform ADLs | Hold ICPi; endocrinology consult; consider admission for IV therapy if myxedema signs |
| Grade 4 | Life-threatening, myxedema coma | Hold ICPi; emergency treatment; IV thyroid hormone replacement |

## Important Considerations
- Distinguishing primary hypothyroidism from secondary/central hypothyroidism (due to ICPi hypophysitis) is necessary.
- In central hypothyroidism, TSH may be low or normal with low free T4.
- Monitor TSH and free thyroxine every 4-6 weeks routinely during ICPi therapy.
- Free thyroxine can be used short-term (2 weeks) to ensure adequacy of therapy in frank hypothyroidism with initially low free T4.

## References
- Brahmer JR, et al. Management of Immune-Related Adverse Events in Patients Treated With Immune Checkpoint Blockade Therapy: ASCO Guideline. J Clin Oncol. 2018;36(17):1714-1768.
- CTCAE v5.0, National Cancer Institute.

## How to Run
bash
python "Immune-Related Adverse Events for Endocrine Toxicities - Hypothyroidism/scripts/main.py" --patient_id <PATIENT_ID>
