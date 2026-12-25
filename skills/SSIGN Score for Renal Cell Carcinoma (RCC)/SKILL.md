---
name: SSIGN Score for Renal Cell Carcinoma (RCC)
description: Predicts progression of clear cell renal cell carcinoma after radical nephrectomy by integrating Stage, Size, Grade, and Necrosis.
inputs:
  - name: patient_id
    type: string
    description: The unique patient identifier in the EHR system
outputs:
  - name: ssign_score
    type: integer
    description: The total SSIGN score (0-17)
  - name: t_category_points
    type: integer
    description: Points assigned based on pathological T category
  - name: n_category_points
    type: integer
    description: Points assigned based on regional lymph node status
  - name: m_category_points
    type: integer
    description: Points assigned based on metastasis category
  - name: size_points
    type: integer
    description: Points assigned based on tumor size (0 if <5cm, 2 if >=5cm)
  - name: grade_points
    type: integer
    description: Points assigned based on tumor nuclear grade
  - name: necrosis_points
    type: integer
    description: Points assigned based on presence of tumor necrosis
---

# SSIGN Score for Renal Cell Carcinoma (RCC)

## Description
The SSIGN (Stage, Size, Grade, and Necrosis) score is a prognostic model developed at the Mayo Clinic that predicts cancer-specific survival and progression risk for patients with clear cell renal cell carcinoma (ccRCC) after radical nephrectomy. It integrates key pathologic features into a unified numeric score.

## Clinical Use Case
This score is used for patients who have undergone radical nephrectomy for clear cell renal cell carcinoma to:
- Estimate the risk of disease progression and cancer-specific mortality
- Guide discussions regarding prognosis
- Inform decisions about adjuvant therapy and surveillance intensity

## Calculation Steps
The SSIGN score is calculated by summing points from the following components:

### Pathological T Category (2002 TNM)
| T Category | Points |
|------------|--------|
| pT1        | 0      |
| pT2        | 1      |
| pT3a-c     | 2      |
| pT4        | 4      |

### Regional Lymph Node Status
| N Category | Points |
|------------|--------|
| pNx or pN0 | 0      |
| pN1 or pN2 | 2      |

### Metastasis Category
| M Category | Points |
|------------|--------|
| M0         | 0      |
| M1         | 4      |

### Tumor Size
| Size        | Points |
|-------------|--------|
| <5 cm       | 0      |
| >=5 cm      | 2      |

### Tumor (Nuclear) Grade
| Grade | Points |
|-------|--------|
| 1 or 2 | 0     |
| 3      | 1     |
| 4      | 3     |

### Tumor Necrosis
| Necrosis | Points |
|----------|--------|
| No       | 0      |
| Yes      | 2      |

## Interpretation
- **Score 0**: ~97.3% 5-year cancer-specific survival (excellent prognosis)
- **Score 1-3**: Low risk, favorable prognosis
- **Score 4-7**: Intermediate risk; recurrence risk is moderate; closer surveillance may be warranted
- **Score 8-10**: High risk; significant recurrence risk; adjuvant therapy discussion recommended
- **Score 11-17**: Very high risk; poor prognosis; aggressive management and adjuvant therapy strongly considered

## References
1. Frank I, Blute ML, Cheville JC, Lohse CM, Weaver AL, Zincke H. An outcome prediction model for patients with clear cell renal cell carcinoma treated with radical nephrectomy based on tumor stage, size, grade and necrosis: the SSIGN score. J Urol. 2002;168(6):2395-2400.
2. Parker WP, et al. Application of the Stage, Size, Grade, and Necrosis (SSIGN) score for clear cell renal cell carcinoma in contemporary patients. Eur Urol. 2017;71(4):569-577.

## How to Run
bash
python SSIGN Score for Renal Cell Carcinoma (RCC)/scripts/main.py --patient_id <PATIENT_ID>

Optional overrides (use when data is not extractable from the EHR):
  --nuclear_grade {1,2,3,4}   Fuhrman/ISUP nuclear grade
  --necrosis {yes,no}          Tumor necrosis status
  --tumor_size FLOAT           Tumor size in cm

Example:
bash
python SSIGN Score for Renal Cell Carcinoma (RCC)/scripts/main.py --patient_id P000732 --nuclear_grade 3 --necrosis yes --tumor_size 7.8
