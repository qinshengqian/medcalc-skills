---
name: Modified Asthma Predictive Index (mAPI)
description: Predicts risk of persistent asthma in young children (≤3 years) with recurrent wheezing (≥4 episodes) based on major and minor atopic criteria.
inputs:
  - name: parental_asthma
    type: boolean
    description: Parental physician-diagnosed asthma
  - name: atopic_dermatitis
    type: boolean
    description: Physician-diagnosed atopic dermatitis
  - name: aeroallergen_sensitization
    type: boolean
    description: Positive skin prick test or specific IgE to at least one aeroallergen
  - name: wheezing_apart_from_colds
    type: boolean
    description: Wheezing episodes triggered apart from colds (e.g., exercise, smoke, allergens)
  - name: eosinophils_gte_4_percent
    type: boolean
    description: Peripheral blood eosinophils >= 4%
  - name: allergic_rhinitis
    type: boolean
    description: Physician-diagnosed allergic rhinitis
  - name: food_allergen_sensitization
    type: boolean
    description: Positive skin prick test or specific IgE to at least one food allergen
outputs:
  - name: major_criteria_count
    type: integer
    description: Number of major criteria met (0-3)
  - name: minor_criteria_count
    type: integer
    description: Number of minor criteria met (0-4)
  - name: mapi_result
    type: string
    description: "POSITIVE or NEGATIVE — Positive indicates high risk for persistent asthma"
---

# Modified Asthma Predictive Index (mAPI)

## Description
The Modified Asthma Predictive Index (mAPI) is a clinical decision tool used to predict the likelihood that a young child (≤3 years old) with recurrent wheezing (≥4 episodes) will develop persistent asthma during school age. It refines the original API by incorporating specific allergen sensitization data rather than just clinical allergy diagnoses.

## Clinical Use Case
- Used in children ≤3 years of age with ≥4 wheezing episodes per year
- Helps distinguish episodic viral wheeze (likely to outgrow) from early-onset asthma (warrants controller therapy)
- Guides decision on initiating inhaled corticosteroid controller medication
- Important for discharge planning after an acute exacerbation in a child not yet formally diagnosed with asthma

## Calculation Steps

### Major Criteria (need ≥1 of 3)
1. **Parental physician-diagnosed asthma** — either parent with a physician diagnosis
2. **Physician-diagnosed atopic dermatitis** — documented by a physician
3. **Aeroallergen sensitization** — ≥1 positive skin prick test or specific IgE to an aeroallergen (dust mite, cat, dog, mold, tree, grass, weed pollen)

### Minor Criteria (need ≥2 of 4)
1. **Wheezing apart from colds** — episodes triggered by exercise, allergen exposure, smoke, or other non-viral triggers
2. **Peripheral blood eosinophils ≥4%** — on complete blood count differential
3. **Physician-diagnosed allergic rhinitis** — documented by a physician
4. **Food allergen sensitization** — ≥1 positive skin prick test or specific IgE to a food allergen (e.g., egg, milk, peanut)

### Scoring Rule
- **mAPI Positive**: ≥1 major criterion AND ≥2 minor criteria
- **mAPI Negative**: Does not meet the above threshold

## Interpretation
- **Positive mAPI**: Child is at significantly increased risk for persistent asthma into school age. Strong consideration for initiating daily inhaled corticosteroid controller therapy, even between exacerbations.
- **Negative mAPI**: Lower risk of persistent asthma; the wheezing pattern is more likely episodic viral wheeze that may resolve. Conservative, episodic management may be appropriate with close follow-up.

## References
1. Castro-Rodríguez JA, Holberg CJ, Wright AL, Martinez FD. A clinical index to define risk of asthma in young children with recurrent wheezing. Am J Respir Crit Care Med. 2000;162(4):1403-1406.
2. Guilbert TW, Morgan WJ, Zeiger RS, et al. Atopic characteristics of children with recurrent wheezing at high risk for the development of childhood asthma. J Allergy Clin Immunol. 2004;114(6):1282-1287.
3. Rodriguez MA, Vega-Drennan DM, Lohman BJ, et al. The modified Asthma Predictive Index. J Allergy Clin Immunol Pract. 2020.

## How to Run
bash
python Modified\ Asthma\ Predictive\ Index\ \(mAPI\)/scripts/main.py --patient_id <PATIENT_ID>
