---
name: Nasopharyngeal Cancer TNM Staging
description: AJCC 8th edition clinical TNM staging for nasopharyngeal carcinoma
inputs:
  - name: patient_id
    type: string
    description: Patient identifier in the EHR system
outputs:
  - name: t_stage
    type: string
    description: Clinical T stage (T0, T1, T2, T3, T4, TX)
  - name: n_stage
    type: string
    description: Clinical N stage (N0, N1, N2, N3, NX)
  - name: m_stage
    type: string
    description: Clinical M stage (M0, M1, MX)
  - name: overall_stage
    type: string
    description: Overall clinical stage group (I, II, III, IVA, IVB)
---

# Nasopharyngeal Cancer TNM Staging

## Description
Calculates the AJCC 8th edition clinical TNM stage for nasopharyngeal carcinoma based on imaging, endoscopic findings, and pathology results from the EHR.

## Clinical Use Case
Used when a patient has suspected or confirmed nasopharyngeal carcinoma, or when evaluating an unknown head and neck primary with cervical lymphadenopathy that could represent nasopharyngeal origin. This includes patients presenting with cervical nodal metastases and an occult primary where nasopharyngeal involvement is being systematically ruled out.

## Calculation Steps

### T Staging (AJCC 8th Edition - Nasopharynx)
- **T0**: No evidence of primary tumor; EBV-positive cervical nodes with no identifiable nasopharyngeal primary. Also assigned when thorough workup (MRI, endoscopy, PET-CT) reveals no nasopharyngeal primary and cervical nodes are fully explained by other confirmed head and neck primaries.
- **T1**: Tumor confined to nasopharynx, or extension to oropharynx and/or nasal cavity without parapharyngeal involvement
- **T2**: Tumor with parapharyngeal extension and/or infiltration of medial pterygoid, lateral pterygoid, and/or prevertebral muscles
- **T3**: Tumor with infiltration of skull base, cervical vertebra, pterygoid structures, and/or paranasal sinuses
- **T4**: Tumor with intracranial extension, involvement of cranial nerves, hypopharynx, orbit, parotid gland, and/or extensive soft tissue infiltration beyond the lateral surface of the lateral pterygoid muscle
- **Tx**: Primary tumor cannot be assessed (insufficient workup or no EBV confirmation when nodes are not otherwise explained)

### N Staging (AJCC 8th Edition - Nasopharynx-specific, differs from other H&N sites)
- **N0**: No regional lymph node metastasis attributable to nasopharyngeal primary. When cervical nodes are present but fully explained by other confirmed head and neck primaries (e.g., oropharyngeal carcinoma), N0 is assigned for the nasopharyngeal site.
- **N1**: Unilateral metastasis in cervical lymph node(s) and/or unilateral retropharyngeal lymph nodes, ≤6 cm, above the supraclavicular fossa
- **N2**: Bilateral metastasis in cervical lymph node(s) and/or bilateral retropharyngeal lymph nodes, ≤6 cm, above the supraclavicular fossa
- **N3**: Metastasis in lymph node(s) >6 cm and/or in the supraclavicular fossa

### M Staging
- **M0**: No distant metastasis. A pulmonary nodule characterized as a potential second primary lung cancer (rather than distant metastasis) should NOT be classified as M1 for the nasopharyngeal primary.
- **M1**: Distant metastasis present

### Stage Grouping
| Stage | T | N | M |
|-------|---|---|---|
| I | T1 | N0 | M0 |
| II | T1 | N1 | M0 |
| II | T2 | N0 | M0 |
| II | T2 | N1 | M0 |
| III | T1 | N2 | M0 |
| III | T2 | N2 | M0 |
| III | T3 | N0 | M0 |
| III | T3 | N1 | M0 |
| III | T3 | N2 | M0 |
| IVA | T1 | N3 | M0 |
| IVA | T2 | N3 | M0 |
| IVA | T3 | N3 | M0 |
| IVA | T4 | N0 | M0 |
| IVA | T4 | N1 | M0 |
| IVA | T4 | N2 | M0 |
| IVA | T4 | N3 | M0 |
| IVB | Any T | Any N | M1 |

Note: T0 is grouped with T1 for stage grouping purposes when no primary is identifiable.

## Interpretation
- Stage I: Early disease confined to nasopharynx without nodal spread, or no nasopharyngeal primary identified after thorough workup
- Stage II: Limited local extension or unilateral nodal disease
- Stage III: Bilateral nodal disease or more extensive local invasion without very advanced features
- Stage IVA: Very advanced nodal disease (>6 cm or supraclavicular) or very advanced local disease
- Stage IVB: Distant metastatic disease

## Key Clinical Considerations
1. **Node attribution**: When multiple head and neck primaries are present, cervical nodes should be attributed to the most likely primary site based on pathology and imaging. Nodes explained by other primaries should not be counted toward nasopharyngeal N staging.
2. **Second primary vs. metastasis**: A solitary pulmonary nodule characterized as a potential second primary lung cancer on imaging and/or diagnostic records should be classified separately, not as M1 for the nasopharyngeal primary.
3. **T0 vs Tx**: T0 requires either EBV-positive cervical nodes with no visible primary, OR thorough negative workup with nodes explained by other primaries. Tx is reserved for cases with insufficient assessment.

## References
- Amin MB, Edge SB, et al. AJCC Cancer Staging Manual. 8th ed. Springer; 2017.
- Pan JJ, et al. Nasopharyngeal Carcinoma: AJCC 8th Edition Staging.

## How to Run
bash
python "Nasopharyngeal Cancer TNM Staging/scripts/main.py" --patient_id <PATIENT_ID>
