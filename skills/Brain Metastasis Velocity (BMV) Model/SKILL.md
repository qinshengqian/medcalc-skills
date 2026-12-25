---
name: Brain Metastasis Velocity (BMV) Model
description: Calculates the rate of distant brain failure (new brain metastases per year) after stereotactic radiosurgery (SRS), used to predict overall survival, neurologic death, and need for salvage whole-brain radiotherapy.
inputs:
  - name: patient_id
    type: string
    description: The patient identifier used to query the EHR database for relevant clinical data.
outputs:
  - name: bmv_score
    type: float
    description: The Brain Metastasis Velocity score (number of new metastases per year since initial SRS).
  - name: new_metastases_count
    type: integer
    description: Number of new brain metastases detected since initial SRS.
  - name: time_interval_years
    type: float
    description: Time interval in years between initial SRS and detection of new metastases.
  - name: risk_category
    type: string
    description: Risk stratification based on BMV score (low <4, intermediate 4-13, high >13).
---

# Brain Metastasis Velocity (BMV) Model

## Description
The Brain Metastasis Velocity (BMV) model is a prognostic metric that quantifies the rate of new brain metastasis development after initial stereotactic radiosurgery (SRS). BMV is calculated as the number of new brain metastases divided by the time interval (in years) between initial SRS and the detection of those new metastases. It was developed and validated as a predictor of overall survival, neurologic death, and need for salvage whole-brain radiotherapy (WBRT) after initial distant brain failure following upfront SRS alone.

## Clinical Use Case
The BMV model is used when a patient who previously underwent stereotactic radiosurgery for brain metastases presents with new intracranial lesions (distant brain failure). It helps clinicians:
- Estimate the tempo of intracranial disease progression
- Guide decisions about whether repeat focal therapy (SRS) or whole-brain radiotherapy is more appropriate
- Determine appropriate MRI surveillance intervals
- Counsel patients realistically about expected intracranial control and prognosis

## Calculation Steps
1. Query the EHR for brain imaging reports, diagnostic records, admission records, and SRS-related orders.
2. Identify the date of initial SRS from the patient's treatment history (order dates, clinical notes with temporal references, or exam date intervals).
3. Determine the number of new brain metastases detected on follow-up imaging since the initial SRS.
4. Calculate the time interval in years between the initial SRS date and the date of the follow-up imaging showing new metastases.
5. If no explicit SRS date is found, search clinical narrative for temporal references (e.g., 'X months ago', 'several weeks', date mentions near SRS/radiosurgery keywords).
6. Compute BMV = Number of new brain metastases / Time interval (years).
7. Classify risk category based on BMV score.
8. If the time interval is approximate, output a clinical caveat noting that verification of the SRS date is recommended.

## Interpretation
| BMV Score | Risk Category | Clinical Implication |
|-----------|--------------|---------------------|
| < 4 | Low | Localized therapy (e.g., repeat SRS) is most appropriate; favorable prognosis |
| 4 - 13 | Intermediate | Consider focal therapy with close surveillance; moderate prognosis |
| > 13 | High | Increased risk of needing WBRT; counsel about likely need for additional therapies; poorer prognosis |

### Key Evidence
- BMV < 4: Median OS ~17.7 months; 1-year freedom from WBRT ~79%
- BMV 4-13: Median OS ~8.8 months; 1-year freedom from WBRT ~48%
- BMV > 13: Median OS ~4.2 months; 1-year freedom from WBRT ~14%

## References
1. Farris M, McTyre ER, Cramer CK, et al. Brain Metastasis Velocity: A Novel Prognostic Metric Associated With Overall Survival, Neurologic Death, and Need for Salvage Whole-Brain Radiotherapy After Upfront Stereotactic Radiosurgery Alone. Int J Radiat Oncol Biol Phys. 2017;98(4):825-833.
2. McTyre ER, Farris M, Contessa J, et al. Multi-institutional validation of brain metastasis velocity, a recently proposed prognostic metric. J Neurooncol. 2020;146(3):509-517.
3. Masters AH, Farris M, McTyre ER, et al. Predictive Modeling of Brain Metastasis Velocity in a Multi-institutional Cohort. Int J Radiat Oncol Biol Phys. 2019;105(1):E1.

## How to Run
Execute the following command to calculate the BMV score for a specific patient:

bash
python "Brain Metastasis Velocity (BMV) Model/scripts/main.py" --patient_id <PATIENT_ID>


Replace `<PATIENT_ID>` with the actual patient identifier (e.g., P000821_1dffec29).