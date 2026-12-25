---
name: International Ovarian Tumor Analysis (IOTA) Simple Rules Risk Assessment
description: Predicts risk of malignancy in adnexal masses using ultrasound features (B-features and M-features) to classify tumors as benign, malignant, or inconclusive.
inputs:
  - name: B1
    type: boolean
    description: Unilocular cyst present
  - name: B2
    type: boolean
    description: Solid components present but <7 mm
  - name: B3
    type: boolean
    description: Acoustic shadows present
  - name: B4
    type: boolean
    description: Smooth multilocular tumor with largest diameter <100 mm
  - name: B5
    type: boolean
    description: No blood flow (color score 1)
  - name: M1
    type: boolean
    description: Irregular solid tumor
  - name: M2
    type: boolean
    description: Ascites present
  - name: M3
    type: boolean
    description: At least 4 papillary structures
  - name: M4
    type: boolean
    description: Irregular multilocular solid tumor with largest diameter >=100 mm
  - name: M5
    type: boolean
    description: Very strong blood flow (color score 4)
outputs:
  - name: classification
    type: string
    description: Classification result - Benign, Malignant, or Inconclusive
  - name: has_B_features
    type: boolean
    description: Whether any benign (B) features are present
  - name: has_M_features
    type: boolean
    description: Whether any malignant (M) features are present
---

# International Ovarian Tumor Analysis (IOTA) Simple Rules Risk Assessment

## Description
The IOTA Simple Rules are a preoperative classification system for ovarian tumors, consisting of five features typical for benign tumors (B-features) and five features typical for malignant tumors (M-features). The rules classify adnexal masses into three categories: benign, malignant, or inconclusive.

## Clinical Use Case
This calculator is used when evaluating a patient with an adnexal mass on ultrasound to determine the risk of malignancy. It is intended for use in patients who are undergoing adnexal surgery. The results help guide presurgical counseling and planning.

## Calculation Steps
1. **Assess B-features (benign features):**
   - B1: Unilocular cyst
   - B2: Solid components present but <7 mm
   - B3: Acoustic shadows present
   - B4: Smooth multilocular tumor with largest diameter <100 mm
   - B5: No blood flow (color score 1)

2. **Assess M-features (malignant features):**
   - M1: Irregular solid tumor
   - M2: Ascites present
   - M3: At least 4 papillary structures
   - M4: Irregular multilocular solid tumor with largest diameter >=100 mm
   - M5: Very strong blood flow (color score 4)

3. **Apply classification rules:**
   - If only B-features are present → **Benign**
   - If only M-features are present → **Malignant**
   - If both B-features and M-features are present, or if neither is present → **Inconclusive**

## Interpretation
- **Benign**: Low risk of malignancy; the ultrasound features are typical of benign tumors.
- **Malignant**: High risk of malignancy; the ultrasound features are typical of malignant tumors. Surgical intervention with oncologic staging should be considered.
- **Inconclusive**: The mass cannot be definitively classified; further evaluation (e.g., expert ultrasound, MRI, or tumor markers) is recommended.

M features are more closely associated with malignancy while B features are more associated with a benign tumor. The presence of M features increases the risk of a tumor being malignant while the presence of B features will decrease the risk.

## How to Run

python scripts/main.py --patient_id <PATIENT_ID>


## References
- Timmerman D, Testa AC, Bourne T, et al. Simple ultrasound-based rules for the diagnosis of ovarian cancer. Ultrasound Obstet Gynecol. 2008;31(6):681-690.
- Timmerman D, Ameye L, Fischerova D, et al. Simple ultrasound rules to distinguish between benign and malignant adnexal masses before surgery: prospective validation by IOTA group. BMJ. 2010;341:c6839.
- Timmerman D, Planchamp F, Bourne T, et al. Predicting the risk of malignancy in adnexal masses based on the IOTA Simple Rules. Am J Obstet Gynecol. 2016;214(6):674-675.