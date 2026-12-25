---
name: Ocular Hypertension Treatment Study (OHTS) Calculator
description: Estimates a patient's 5-year risk of developing primary open-angle glaucoma (POAG) from ocular hypertension using the OHTS point system, and provides risk-based management recommendations.
inputs:
  - name: age
    type: integer
    description: Patient age in years
  - name: mean_iop
    type: float
    description: Mean intraocular pressure in mmHg (average of both eyes, multiple measurements)
  - name: mean_cct
    type: integer
    description: Mean central corneal thickness in microns (average of both eyes)
  - name: mean_vcd_ratio
    type: float
    description: Mean vertical cup-to-disc ratio by contour (average of both eyes)
  - name: mean_psd
    type: float
    description: Mean pattern standard deviation in dB from Humphrey or Octopus visual field testing
outputs:
  - name: ohts_score
    type: integer
    description: Total OHTS point score (range 0-20)
  - name: recommendation
    type: string
    description: Risk-based management recommendation
---

# Ocular Hypertension Treatment Study (OHTS) Calculator

## Description
The OHTS Calculator estimates the 5-year risk of developing primary open-angle glaucoma (POAG) in patients with ocular hypertension. It uses a simplified point system derived from the Ocular Hypertension Treatment Study, which was a large prospective randomized clinical trial. The calculator assigns points across five predictive factors and provides management recommendations based on the total score.

## Clinical Use Case
This calculator is used for patients diagnosed with ocular hypertension (elevated intraocular pressure without evidence of glaucomatous optic neuropathy or visual field loss) to help guide decisions about initiating IOP-lowering therapy versus continued observation.

## Calculation Steps

### Step 1: Assign Points for Each Variable

| Variable | Range | Points |
|----------|-------|--------|
| **Age (years)** | <45 | 0 |
| | 45–54 | +1 |
| | 55–64 | +2 |
| | 65–74 | +3 |
| | ≥75 | +4 |
| **Mean IOP (mmHg)** | <22 | 0 |
| | 22 to <24 | +1 |
| | 24 to <26 | +2 |
| | 26 to <28 | +3 |
| | ≥28 | +4 |
| **Mean CCT (µm)** | >600 | 0 |
| | 576–600 | +1 |
| | 551–575 | +2 |
| | 526–550 | +3 |
| | ≤525 | +4 |
| **Mean Vertical Cup-to-Disc Ratio** | <0.3 | 0 |
| | 0.3 to <0.4 | +1 |
| | 0.4 to <0.5 | +2 |
| | 0.5 to <0.6 | +3 |
| | ≥0.6 | +4 |
| **Mean PSD (dB)** | <1.8 | 0 |
| | 1.8 to <2.0 | +1 |
| | 2.0 to <2.4 | +2 |
| | 2.4 to <2.8 | +3 |
| | ≥2.8 | +4 |

### Step 2: Sum All Points
Total Score = Age Points + IOP Points + CCT Points + VCD Ratio Points + PSD Points

### Step 3: Interpret the Score
- **Score 0–6**: Observe every 6 months (lower risk)
- **Score 7–12**: Counsel about risks and benefits of starting treatment versus close observation (moderate risk)
- **Score >12**: Strongly consider initiating treatment (higher risk)

## Interpretation
The OHTS point score ranges from 0 to 20, with higher scores indicating greater 5-year risk of conversion to POAG. The score helps clinicians and patients make shared decisions about whether to initiate IOP-lowering therapy or continue monitoring. Key risk factors include older age, higher IOP, thinner corneas, larger cup-to-disc ratios, and higher PSD values.

## How to Run
bash
python "Ocular Hypertension Treatment Study (OHTS) Calculator/scripts/main.py" --patient_id <PATIENT_ID>


## References
- Kass MA, Heuer DK, Higginbotham EJ, et al. The Ocular Hypertension Treatment Study: a randomized trial determines that topical ocular hypotensive medication delays or prevents the onset of primary open-angle glaucoma. Arch Ophthalmol. 2002;120(6):701-713.
- Gordon MO, Beiser JA, Brandt JD, et al. The Ocular Hypertension Treatment Study: baseline factors that predict the onset of primary open-angle glaucoma. Arch Ophthalmol. 2002;120(6):714-720.
- Medeiros FA, Weinreb RN, Sample PA, et al. Validation of a predictive model to estimate the risk of conversion from ocular hypertension to glaucoma. Arch Ophthalmol. 2005;123(10):1351-1360.