---
name: Attia Criteria for Evaluation of Pharyngitis
description: Estimate likelihood of Streptococcal pharyngitis as the etiology for sore throat using clinical findings
inputs:
  - name: scarlatiniform_rash
    type: boolean
    description: Whether a scarlatiniform rash is present on examination
  - name: cervical_lymphadenopathy
    type: boolean
    description: Whether moderate to severe cervical node lymphadenopathy (swelling and tenderness) is present
  - name: tonsillar_swelling_or_exudate
    type: boolean
    description: Whether moderate to severe tonsillar swelling or exudate is present
  - name: absence_of_coryza
    type: boolean
    description: Whether coryza (rhinorrhea/nasal congestion) is absent
outputs:
  - name: attia_score
    type: integer
    description: Total Attia score (0-4)
  - name: risk_category
    type: string
    description: Risk category (Low, Intermediate, or High)
  - name: post_test_probability
    type: float
    description: Post-test probability of Group A Streptococcal pharyngitis (%)
---

# Attia Criteria for Evaluation of Pharyngitis

## Description
The Attia criteria are four historical and physical examination findings derived to predict the likelihood of bacterial Group A beta-hemolytic Streptococcal (GABHS) infection as the etiology for pharyngitis. The criteria were originally developed for pediatric patients (aged 6 months to 18 years) presenting with sore throat.

## Clinical Use Case
This calculator is used when evaluating a patient (particularly pediatric) who presents with sore throat to estimate the pretest probability of streptococcal pharyngitis. It helps clinicians decide whether to test, test and treat, or neither test nor treat for suspected GABHS.

## Calculation Steps
1. Assess each of the four clinical variables:
   - **Scarlatiniform rash present**: +1 point
   - **Moderate to severe cervical node lymphadenopathy** (swelling and tenderness): +1 point
   - **Moderate to severe tonsillar swelling or exudate**: +1 point
   - **Absence of coryza** (no rhinorrhea/nasal congestion): +1 point
2. Sum the points for a total score (range 0-4)
3. Map the score to risk category and post-test probability:
   - **0 points**: Low likelihood (Post-test probability ~12%)
   - **1-3 points**: Intermediate likelihood (Post-test probability ~36%)
   - **4 points**: High likelihood (Post-test probability ~79%)

## Interpretation
- **Low risk (score 0)**: Probability of GABHS is low (~12%). Consider no testing and no treatment.
- **Intermediate risk (score 1-3)**: Probability of GABHS is moderate (~36%). Consider rapid antigen testing; treat if positive.
- **High risk (score 4)**: Probability of GABHS is high (~79%). Consider testing and empiric treatment.

Note: The original validation study found that a score of 4-5 (maximum score 5) had a post-test probability of 79% for culture-positive GABHS. Some implementations weight the scarlatiniform rash as 2 points, yielding a maximum score of 5.

## How to Run
bash
python "Attia Criteria for Evaluation of Pharyngitis/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Attia M, Zaoutis T, Eppes S, et al. Multivariate predictive models for group A beta-hemolytic streptococcal pharyngitis in children. Acad Emerg Med 1999;6:8-13.
2. Attia MW, Zaoutis T, Klein JD, Meier FA. Performance of a predictive model for streptococcal pharyngitis in children. Arch Pediatr Adolesc Med. 2001;155:687-91.
3. Le Marechal F, Martinot A, Duhamel A, Pruvost I, Dubos F. Streptococcal pharyngitis in children: A meta-analysis of clinical decision rules and their clinical variables. BMJ Open 2013;3.