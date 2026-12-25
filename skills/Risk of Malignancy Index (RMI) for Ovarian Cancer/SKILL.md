---
name: Risk of Malignancy Index (RMI) for Ovarian Cancer
description: Calculates the RMI score to estimate the risk of malignancy in ovarian/adnexal masses, integrating ultrasound features, menopausal status, and CA-125 serum level.
inputs:
  - name: ultrasound_features
    type: string
    description: List of abnormal ultrasound features present (multilocular, solid areas, bilateral lesions, ascites, intra-abdominal metastases)
  - name: menopausal_status
    type: string
    description: Whether the patient is premenopausal or postmenopausal
  - name: ca125
    type: float
    description: Serum CA-125 level in U/mL
outputs:
  - name: rmi_score
    type: float
    description: The calculated Risk of Malignancy Index score
  - name: risk_category
    type: string
    description: Risk stratification category (Low, Moderate, or High)
---

# Risk of Malignancy Index (RMI) for Ovarian Cancer

## Description
The Risk of Malignancy Index (RMI) is a simple scoring system developed by Jacobs et al. (1990) and refined by Tingulstad et al. (1996, 1999) to help classify ovarian tumors as benign or malignant. It combines three clinical parameters: ultrasound findings, menopausal status, and serum CA-125 level.

## Clinical Use Case
Used when an adnexal mass is identified on imaging and there is a need to stratify the risk of ovarian malignancy. The RMI helps determine whether a patient should be referred to a gynecologic oncologist for surgical management or can be managed by a general gynecologist. NICE guidelines recommend using RMI I to assess ovarian cancer risk in women with an ovarian cyst or mass.

## Calculation Steps

### Step 1: Ultrasound Score (U)
Count the number of abnormal ultrasound features from the following five:
1. Multilocular cyst
2. Solid areas
3. Bilateral lesions
4. Ascites present
5. Intra-abdominal metastatic deposits

Assign U score:
- **U = 0**: No abnormal features
- **U = 1**: One abnormal feature
- **U = 3**: Two or more abnormal features

### Step 2: Menopausal Status Score (M)
- **M = 1**: Premenopausal
- **M = 3**: Postmenopausal (defined as ≥12 months since last menstrual period, or age ≥50 with prior hysterectomy)

### Step 3: CA-125 Level
Use the serum CA-125 value directly in U/mL.

### Step 4: Calculate RMI
**RMI = U × M × CA-125**

## Interpretation
| RMI Score | Risk Category | Recommended Management |
|-----------|---------------|----------------------|
| < 25 | Low risk | General gynecologist management; routine follow-up |
| 25–250 | Moderate risk | Consider referral to gynecologic oncology; further imaging may be warranted |
| > 250 | High risk | Direct referral to gynecologic oncology for surgical staging and debulking |

## How to Run

python "Risk of Malignancy Index (RMI) for Ovarian Cancer/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Jacobs I, Oram D, Fairbanks J, Turner J, Frost C, Grudzinskas JG. A risk of malignancy index incorporating CA 125, ultrasound and menopausal status for the accurate preoperative diagnosis of ovarian cancer. Br J Obstet Gynaecol. 1990;97(10):922-929.
2. Tingulstad S, Hagen B, Skjeldestad FE, et al. Evaluation of a risk of malignancy index based on serum CA125, ultrasound findings and menopausal status in the pre-operative diagnosis of pelvic masses. Br J Obstet Gynaecol. 1996;103(8):826-831.
3. NICE Guideline NG122: Ovarian cancer: recognition and initial management. 2023.