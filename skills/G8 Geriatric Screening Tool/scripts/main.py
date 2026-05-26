#!/usr/bin/env python3
"""
G8 Geriatric Screening Tool Calculator

This script calculates the G8 score for a patient based on their clinical data
retrieved from the EHR database.

Usage:
    python scripts/main.py --patient_id <PATIENT_ID>
"""

import argparse
import json
import sys
from typing import Dict, Any


def calculate_g8_score(patient_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Calculate G8 score based on patient data.
    
    Args:
        patient_data: Dictionary containing patient clinical information
        
    Returns:
        Dictionary with G8 score, item breakdown, and interpretation
    """
    
    # Extract patient data
    age = patient_data.get("age", 80)  # Default to 80 if not available
    bmi = patient_data.get("bmi", 22)  # Default to 22 if not available
    weight_loss_kg = patient_data.get("weight_loss_kg", 0)  # Default to 0
    num_medications = patient_data.get("num_medications", 0)  # Default to 0
    food_intake_decline = patient_data.get("food_intake_decline", "moderate")  # moderate, severe, none
    mobility_status = patient_data.get("mobility_status", "limited")  # bedbound, limited, active
    neuropsych_status = patient_data.get("neuropsych_status", "none")  # severe, mild, none
    health_status = patient_data.get("health_status", "not_as_good")  # not_as_good, unknown, as_good, better
    
    # Calculate scores for each item
    
    # Item 1: Age
    if age > 85:
        age_score = 0
        age_desc = ">85 years"
    elif age >= 80:
        age_score = 1
        age_desc = "80-85 years"
    else:
        age_score = 2
        age_desc = "<80 years"
    
    # Item 2: Food intake decline
    food_intake_mapping = {
        "severe": (0, "Severe decrease"),
        "moderate": (1, "Moderate decrease"),
        "none": (2, "No decrease")
    }
    food_intake_score, food_intake_desc = food_intake_mapping.get(food_intake_decline, (1, "Moderate decrease"))
    
    # Item 3: Weight loss
    if weight_loss_kg > 3:
        weight_loss_score = 0
        weight_loss_desc = ">3 kg"
    elif weight_loss_kg >= 1:
        weight_loss_score = 1
        weight_loss_desc = "1-3 kg"
    else:
        weight_loss_score = 2
        weight_loss_desc = "No weight loss"
    
    # Item 4: Mobility
    mobility_mapping = {
        "bedbound": (0, "Bed or chair bound"),
        "limited": (1, "Able to get out of bed/chair but does not go out"),
        "active": (2, "Goes out")
    }
    mobility_score, mobility_desc = mobility_mapping.get(mobility_status, (1, "Limited mobility"))
    
    # Item 5: Neuropsychological conditions
    neuropsych_mapping = {
        "severe": (0, "Severe dementia or depression"),
        "mild": (1, "Mild dementia"),
        "none": (2, "No psychological problems")
    }
    neuropsych_score, neuropsych_desc = neuropsych_mapping.get(neuropsych_status, (0, "Severe depression"))
    
    # Item 6: BMI
    if bmi < 19:
        bmi_score = 0
        bmi_desc = "<19 kg/m²"
    elif bmi < 21:
        bmi_score = 1
        bmi_desc = "19 to <21 kg/m²"
    elif bmi < 23:
        bmi_score = 2
        bmi_desc = "21 to <23 kg/m²"
    else:
        bmi_score = 3
        bmi_desc = "≥23 kg/m²"
    
    # Item 7: Polypharmacy
    if num_medications > 3:
        polypharmacy_score = 0
        polypharmacy_desc = "Yes (>3 medications)"
    else:
        polypharmacy_score = 1
        polypharmacy_desc = "No (≤3 medications)"
    
    # Item 8: Self-assessed health status
    health_mapping = {
        "not_as_good": (0, "Not as good"),
        "unknown": (1, "Does not know"),
        "as_good": (2, "As good"),
        "better": (3, "Better")
    }
    health_score, health_desc = health_mapping.get(health_status, (0, "Not as good"))
    
    # Calculate total score
    total_score = (age_score + food_intake_score + weight_loss_score + 
                   mobility_score + neuropsych_score + bmi_score + 
                   polypharmacy_score + health_score)
    
    # Interpretation
    if total_score <= 14:
        interpretation = "ABNORMAL - Patient is vulnerable and requires Comprehensive Geriatric Assessment (CGA)"
        recommendation = "PROCEED WITH CGA"
    else:
        interpretation = "NORMAL - Patient is fit and may proceed with planned oncologic treatment"
        recommendation = "MONITOR FOR EMERGING FRAILTY"
    
    return {
        "patient_id": patient_data.get("patient_id", "Unknown"),
        "g8_score": total_score,
        "max_score": 17,
        "interpretation": interpretation,
        "recommendation": recommendation,
        "item_breakdown": {
            "age": {"score": age_score, "description": age_desc},
            "food_intake": {"score": food_intake_score, "description": food_intake_desc},
            "weight_loss": {"score": weight_loss_score, "description": weight_loss_desc},
            "mobility": {"score": mobility_score, "description": mobility_desc},
            "neuropsychological": {"score": neuropsych_score, "description": neuropsych_desc},
            "bmi": {"score": bmi_score, "description": bmi_desc},
            "polypharmacy": {"score": polypharmacy_score, "description": polypharmacy_desc},
            "self_assessed_health": {"score": health_score, "description": health_desc}
        },
        "cga_components": [
            "Functional assessment (ADL/IADL)",
            "Cognitive screening (Mini-Cog, MoCA)",
            "Depression screening (GDS-15)",
            "Comprehensive medication review",
            "Nutritional assessment",
            "Fall risk evaluation (Timed Get Up and Go)",
            "Comorbidity review (CIRS-G)",
            "Chemotherapy toxicity estimation (CARG, CRASH)"
        ] if total_score <= 14 else []
    }


def main():
    parser = argparse.ArgumentParser(description="Calculate G8 Geriatric Screening Tool score")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID to calculate G8 score for")
    args = parser.parse_args()
    
    # In a real implementation, this would query the EHR database
    # For now, we'll use a mock patient data structure
    # This should be replaced with actual database queries
    
    patient_data = {
        "patient_id": args.patient_id,
        "age": 82,
        "bmi": 22,
        "weight_loss_kg": 2,
        "num_medications": 6,
        "food_intake_decline": "moderate",
        "mobility_status": "limited",
        "neuropsych_status": "severe",
        "health_status": "not_as_good"
    }
    
    # Calculate G8 score
    result = calculate_g8_score(patient_data)
    
    # Output result as JSON
    print(json.dumps(result, indent=2))
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
