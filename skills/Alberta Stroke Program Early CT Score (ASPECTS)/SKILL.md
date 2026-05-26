---
name: Alberta Stroke Program Early CT Score (ASPECTS)
description: Quantifies the extent of early ischemic changes on noncontrast head CT in acute stroke patients within the MCA territory
inputs:
  - name: patient_id
    type: string
    description: Patient identifier used to retrieve CT examination reports from the EHR
outputs:
  - name: aspects_score
    type: integer
    description: ASPECTS score ranging from 0 to 10 (lower = more extensive ischemic changes)
  - name: affected_regions
    type: string
    description: List of MCA territory regions showing early ischemic changes
  - name: preserved_regions
    type: string
    description: List of MCA territory regions without early ischemic changes
---

# Alberta Stroke Program Early CT Score (ASPECTS)

## Description
ASPECTS is a standardized scoring system used to quantify the extent of early ischemic changes on noncontrast head CT in patients with suspected acute ischemic stroke in the middle cerebral artery (MCA) territory. It provides an objective, reproducible method for assessing the burden of ischemic injury, which is critical for treatment decision-making.

## Clinical Use Case
- Used in the emergency department evaluation of acute stroke patients after a noncontrast head CT has been obtained
- Helps guide decisions about thrombolytic therapy (tPA) and endovascular thrombectomy
- An ASPECTS score ≤ 6 suggests extensive early ischemic changes and is associated with poorer functional outcomes
- An ASPECTS score ≥ 8 is generally considered favorable for thrombolytic therapy
- Used in conjunction with NIHSS and clinical assessment to determine treatment eligibility

## Calculation Steps

### ASPECTS Regions (10 total)

**At the ganglionic level (basal ganglia level):**
1. **C** - Caudate head
2. **L** - Lentiform nucleus (putamen + globus pallidus)
3. **IC** - Internal capsule (posterior limb)
4. **I** - Insular ribbon
5. **M1** - Anterior MCA cortex (lateral to caudate)
6. **M2** - MCA cortex lateral to the insular ribbon (operculum)

**At the supraganglionic level (2 cm above basal ganglia):**
7. **M3** - Posterior MCA cortex
8. **M4** - Anterior MCA cortex (superior)
9. **M5** - MCA cortex superior to M2
10. **M6** - MCA cortex superior to M3

### Scoring Method
- Start with a score of **10** (normal CT, no ischemic changes)
- Subtract **1 point** for each region showing early ischemic changes:
  - Loss of gray-white differentiation
  - Hypoattenuation
  - Sulcal effacement
  - Focal swelling

### Interpretation
- **10**: No early ischemic changes
- **8-9**: Minimal early ischemic changes (favorable for treatment)
- **7**: Moderate early ischemic changes
- **≤6**: Extensive early ischemic changes (associated with poor outcomes; consider carefully before aggressive intervention)
- **0**: Diffuse ischemic involvement of entire MCA territory

## How to Run
bash
python "Alberta Stroke Program Early CT Score (ASPECTS)/scripts/main.py" --patient_id <PATIENT_ID>


## References
1. Barber PA, Demchuk AM, Zhang J, Buchan AM. Validity and reliability of a quantitative computed tomography score in predicting outcome of hyperacute stroke before thrombolytic therapy. ASPECTS Study Group. Alberta Stroke Programme Early CT Score. Lancet. 2000;355(9216):1670-1674.
2. Pexman JH, Barber PA, Hill MD, et al. Use of the Alberta Stroke Program Early CT Score (ASPECTS) for assessing CT scans in patients with acute stroke. AJNR Am J Neuroradiol. 2001;22(8):1534-1542.