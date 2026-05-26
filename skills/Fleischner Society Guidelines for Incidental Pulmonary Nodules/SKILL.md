---
name: Fleischner Society Guidelines for Incidental Pulmonary Nodules
description: Classifies management recommendations for incidental pulmonary nodules based on nodule type, size, and patient risk factors per the 2017 Fleischner Society guidelines.
inputs:
  - name: patient_id
    type: string
    description: Patient identifier for retrieving clinical data from EHR
  - name: nodule_size_mm
    type: float
    description: Size of the pulmonary nodule in millimeters
  - name: nodule_type
    type: string
    description: Type of nodule - solid, ground-glass (pure GGO), or part-solid
  - name: nodule_morphology
    type: string
    description: Morphological features of the nodule (e.g., spiculated, smooth, lobulated)
  - name: nodule_location
    type: string
    description: Lobe location of the nodule (upper lobe vs other)
  - name: age
    type: integer
    description: Patient age in years
  - name: smoking_status
    type: string
    description: Smoking status - never, former, or current
  - name: cancer_history
    type: boolean
    description: Whether the patient has a history of extrathoracic malignancy
  - name: multiple_nodules
    type: boolean
    description: Whether multiple nodules are present
outputs:
  - name: risk_category
    type: string
    description: Patient risk category (low or high) based on clinical factors
  - name: nodule_size_category
    type: string
    description: Size category of the nodule per Fleischner classification
  - name: recommendation
    type: string
    description: Management recommendation based on Fleischner Society 2017 guidelines
---

# Fleischner Society Guidelines for Incidental Pulmonary Nodules

## Description
The 2017 Fleischner Society Guidelines provide evidence-based recommendations for the management of incidentally detected pulmonary nodules on CT scans. The guidelines differentiate management based on nodule type (solid, ground-glass, part-solid), size categories, and patient risk factors.

## Clinical Use Case
Used when a pulmonary nodule is incidentally detected on CT imaging to determine appropriate follow-up strategy, need for further diagnostic workup (PET/CT, biopsy), or intervention.

## Calculation Steps

### Step 1: Determine Nodule Type
- **Solid nodule**: Homogeneous soft-tissue attenuation that obscures underlying structures
- **Pure ground-glass (GGO)**: Hazy increased attenuation that does not obscure underlying structures
- **Part-solid**: Contains both solid and ground-glass components

### Step 2: Categorize Nodule Size
For **solid** nodules:
- <6 mm: Small
- 6-8 mm: Intermediate
- >8 mm: Large

For **ground-glass/part-solid** nodules:
- <6 mm: Small
- ≥6 mm: Persistent/larger

### Step 3: Determine Risk Category
**High-risk** features (any of the following):
- Age > 40 years
- Current or former smoking history
- History of extrathoracic malignancy
- Spiculated nodule morphology
- Upper lobe location
- Larger nodule size
- Presence of multiple nodules

**Low-risk**: None of the above risk factors

### Step 4: Apply Recommendations

#### Solid Nodules:
| Size | Low Risk | High Risk |
|------|----------|-----------|
| <6 mm | No follow-up needed | Optional CT at 12 months |
| 6-8 mm | CT at 6-12 months, then 18-24 months | CT at 6-12 months, then 18-24 months |
| >8 mm | CT at 3 months, consider PET/CT or tissue sampling | CT at 3 months, consider PET/CT or tissue sampling; more aggressive workup warranted |

#### Pure Ground-Glass Nodules:
| Size | Low Risk | High Risk |
|------|----------|-----------|
| <6 mm | No follow-up needed | Optional CT at 12 months |
| ≥6 mm (persistent) | CT at 6-12 months, then at 2 and 3 years | CT at 6-12 months, then at 2 and 3 years |

#### Part-Solid Nodules:
| Size | Low Risk | High Risk |
|------|----------|-----------|
| <6 mm | No follow-up needed | Optional CT at 12 months |
| ≥6 mm | CT at 3-6 months; if persistent, PET/CT and/or tissue sampling | CT at 3-6 months; if persistent, PET/CT and/or tissue sampling |

## Interpretation
- For nodules >8 mm (solid) or ≥6 mm (part-solid), the guidelines recommend more aggressive diagnostic workup including PET/CT, tissue sampling, or both
- High-risk patients warrant lower thresholds for aggressive workup
- Spiculated morphology and upper lobe location are independent risk factors favoring more aggressive management
- Clinical context (such as concurrent pleural effusion suspicious for malignancy) may warrant deviation from guidelines toward more aggressive approach

## References
- MacMahon H, Naidich DP, Goo JM, et al. Guidelines for Management of Incidental Pulmonary Nodules Detected on CT Images: From the Fleischner Society 2017. Radiology. 2017;284(1):228-243.

## How to Run
bash
python "Fleischner Society Guidelines for Incidental Pulmonary Nodules/scripts/main.py" --patient_id <PATIENT_ID>
