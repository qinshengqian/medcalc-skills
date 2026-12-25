#!/usr/bin/env python3
"""
Tisdale Risk Score for QT Prolongation Calculator

Predicts risk of QTc interval prolongation (>500 ms or increase >60 ms from baseline)
in hospitalized patients.

Reference: Tisdale JE, et al. Development and validation of a risk score to predict
QT interval prolongation in hospitalized patients. Circ Cardiovasc Qual Outcomes.
2013;6(4):479-487.
"""

import argparse
import asyncio
import json
import os
import re
from datetime import datetime
from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Fetch all required patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    data = {
        "age": None,
        "gender": None,
        "potassium": None,
        "qtc": None,
        "loop_diuretic": False,
        "diagnoses": [],
        "medications": [],
    }

    def parse_result(result):
        """Parse the result from MCP execute, handling various formats."""
        def extract_rows(obj):
            """Recursively extract rows from nested result structures."""
            if isinstance(obj, list):
                # Check if it's a list of dicts with 'result' key (MCP wrapper)
                if len(obj) > 0 and isinstance(obj[0], dict) and "result" in obj[0]:
                    inner = obj[0]["result"]
                    if isinstance(inner, str):
                        try:
                            parsed = json.loads(inner)
                            return extract_rows(parsed)
                        except:
                            return []
                    return extract_rows(inner)
                return obj
            if isinstance(obj, dict):
                if "result" in obj:
                    return extract_rows(obj["result"])
                # It might be a single row dict
                return [obj]
            if isinstance(obj, str):
                try:
                    parsed = json.loads(obj)
                    return extract_rows(parsed)
                except:
                    return []
            return []

        return extract_rows(result)

    # 1. Get patient demographics (gender)
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT gender, birth_date FROM patient_information WHERE patient_id = '{patient_id}' AND is_valid = true;"
        },
    )
    rows = parse_result(result)
    if rows:
        data["gender"] = rows[0].get("gender")
        birth_date = rows[0].get("birth_date")
        if birth_date:
            try:
                bd = datetime.strptime(birth_date, "%Y-%m-%d")
                data["age"] = (datetime.now() - bd).days // 365
            except:
                pass

    # 2. Get patient age from examination_report if not found
    if data["age"] is None:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT patient_age, patient_age_unit FROM examination_report WHERE patient_id = '{patient_id}' AND is_valid = true LIMIT 1;"
            },
        )
        rows = parse_result(result)
        if rows:
            age_val = rows[0].get("patient_age")
            age_unit = rows[0].get("patient_age_unit", "")
            if age_val is not None and "year" in str(age_unit).lower():
                data["age"] = int(age_val)

    # 3. Get medications from order_inpatient
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT order_name, drug_flag FROM order_inpatient WHERE patient_id = '{patient_id}' AND is_valid = true AND drug_flag IN ('Y', '1') ORDER BY order_name;"
        },
    )
    rows = parse_result(result)
    med_list = [r["order_name"] for r in rows if isinstance(r, dict)]

    # 3b. Also extract medications from admission_record document_content
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT document_content FROM admission_record WHERE patient_id = '{patient_id}' AND is_valid = true;"
        },
    )
    rows = parse_result(result)
    for row in rows:
        if isinstance(row, dict):
            doc = row.get("document_content", "")
            if doc:
                # Extract the Medications: section
                med_match = re.search(r'Medications:\s*(.+?)(?:\n\n|Allergies:|Physical Exam:)', doc, re.DOTALL)
                if med_match:
                    med_text = med_match.group(1)
                    # Split by semicolons or newlines to get individual medications
                    for med_line in re.split(r'[;\n]', med_text):
                        med_line = med_line.strip()
                        if med_line and len(med_line) > 3:
                            med_list.append(med_line)

    data["medications"] = list(set(med_list))

    # 4. Get potassium
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT test_result FROM laboratory_result WHERE patient_id = '{patient_id}' AND is_valid = true AND test_item_name ILIKE '%potassium%' ORDER BY report_time DESC LIMIT 1;"
        },
    )
    rows = parse_result(result)
    if rows:
        try:
            data["potassium"] = float(rows[0]["test_result"])
        except (ValueError, TypeError):
            pass

    # 5. Get QTc from ECG
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT exam_findings, exam_conclusion FROM examination_report WHERE patient_id = '{patient_id}' AND is_valid = true AND (exam_type ILIKE '%cardiol%' OR exam_item_name ILIKE '%electro%' OR exam_findings ILIKE '%QT%' OR exam_findings ILIKE '%ECG%' OR exam_findings ILIKE '%EKG%') ORDER BY report_time ASC LIMIT 1;"
        },
    )
    rows = parse_result(result)
    if rows:
        text = (rows[0].get("exam_findings", "") or "") + " " + (rows[0].get("exam_conclusion", "") or "")
        # Try to find QTc value in the text - multiple patterns
        qtc_match = re.search(r'QTc\s*(\d+(?:\.\d+)?)', text, re.IGNORECASE)
        if qtc_match:
            data["qtc"] = float(qtc_match.group(1))
        else:
            # Try 'QT interval ~XXX ms' or 'QT XXX ms' pattern
            qtc_match = re.search(r'QT(?:c|\s+interval)?\s*[:~]?\s*(\d+(?:\.\d+)?)\s*ms', text, re.IGNORECASE)
            if qtc_match:
                data["qtc"] = float(qtc_match.group(1))
            else:
                # Try other patterns
                qtc_match = re.search(r'QT[cC]?[:\s]*(\d+(?:\.\d+)?)\s*ms', text)
                if qtc_match:
                    data["qtc"] = float(qtc_match.group(1))

    # 6. Get diagnoses
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT diagnosis_name FROM diagnostic_record WHERE patient_id = '{patient_id}' AND is_valid = true;"
        },
    )
    rows = parse_result(result)
    data["diagnoses"] = [r["diagnosis_name"] for r in rows]

    try:
        await manager.cleanup()
    except:
        pass
    return data


def calculate_tisdale_score(data: dict) -> dict:
    """Calculate the Tisdale Risk Score."""
    score = 0
    details = []

    # 1. Age >= 68 years (+1)
    age = data.get("age")
    if age is not None and age >= 68:
        score += 1
        details.append({"criterion": "Age >= 68 years", "points": 1, "met": True, "value": f"{age} years"})
    else:
        details.append({"criterion": "Age >= 68 years", "points": 0, "met": False, "value": f"{age} years" if age else "Unknown"})

    # 2. Female sex (+1)
    gender = data.get("gender", "")
    if gender and gender.lower() == "female":
        score += 1
        details.append({"criterion": "Female sex", "points": 1, "met": True, "value": gender})
    else:
        details.append({"criterion": "Female sex", "points": 0, "met": False, "value": gender or "Unknown"})

    # 3. Loop diuretic (+1)
    LOOP_DIURETICS = [
        "furosemide", "bumetanide", "torsemide", "ethacrynic acid",
        "lasix", "bumex", "demadex", "edecrin"
    ]
    medications = data.get("medications", [])
    on_loop_diuretic = any(
        any(ld in med.lower() for ld in LOOP_DIURETICS)
        for med in medications
    )
    if on_loop_diuretic:
        score += 1
        details.append({"criterion": "On loop diuretic", "points": 1, "met": True, "value": "Yes"})
    else:
        details.append({"criterion": "On loop diuretic", "points": 0, "met": False, "value": "No"})

    # 4. Potassium <= 3.5 mEq/L (+2)
    potassium = data.get("potassium")
    if potassium is not None and potassium <= 3.5:
        score += 2
        details.append({"criterion": "Potassium <= 3.5 mEq/L", "points": 2, "met": True, "value": f"{potassium} mEq/L"})
    else:
        details.append({"criterion": "Potassium <= 3.5 mEq/L", "points": 0, "met": False, "value": f"{potassium} mEq/L" if potassium else "Unknown"})

    # 5. Admission QTc >= 450 msec (+2)
    qtc = data.get("qtc")
    # Also check diagnoses/ECG conclusions for prolonged QTc as fallback
    diagnoses_text_qtc = " ".join(data.get("diagnoses", [])).lower()
    qtc_prolonged_by_diagnosis = any(kw in diagnoses_text_qtc for kw in ["prolonged qt", "prolonged qtc", "qtc prolongation"])
    if qtc is not None and qtc >= 450:
        score += 2
        details.append({"criterion": "Admission QTc >= 450 msec", "points": 2, "met": True, "value": f"{qtc} ms"})
    elif qtc_prolonged_by_diagnosis:
        score += 2
        details.append({"criterion": "Admission QTc >= 450 msec", "points": 2, "met": True, "value": "Prolonged QTc per diagnosis/ECG conclusion"})
    else:
        details.append({"criterion": "Admission QTc >= 450 msec", "points": 0, "met": False, "value": f"{qtc} ms" if qtc else "Unknown"})

    # 6. Admitted for acute MI (+2)
    diagnoses = data.get("diagnoses", [])
    diagnoses_text = " ".join(diagnoses).lower()
    mi_keywords = [r"\bmyocardial infarction\b", r"\bacute mi\b", r"\bstemi\b", r"\bnstemi\b", r"\bacute coronary\b"]
    admitted_for_mi = any(re.search(kw, diagnoses_text) for kw in mi_keywords)
    if admitted_for_mi:
        score += 2
        details.append({"criterion": "Admitted for acute MI", "points": 2, "met": True, "value": "Yes"})
    else:
        details.append({"criterion": "Admitted for acute MI", "points": 0, "met": False, "value": "No"})

    # 7. Admitted for sepsis (+3)
    sepsis_keywords = [r"\bsepsis\b", r"\bseptic\b", r"\bsepticemia\b"]
    admitted_for_sepsis = any(re.search(kw, diagnoses_text) for kw in sepsis_keywords)
    if admitted_for_sepsis:
        score += 3
        details.append({"criterion": "Admitted for sepsis", "points": 3, "met": True, "value": "Yes"})
    else:
        details.append({"criterion": "Admitted for sepsis", "points": 0, "met": False, "value": "No"})

    # 8. Admitted for heart failure (+3)
    hf_keywords = [r"\bheart failure\b", r"\bcardiac failure\b", r"\bchf\b", r"\bcongestive heart\b"]
    admitted_for_hf = any(re.search(kw, diagnoses_text) for kw in hf_keywords)
    if admitted_for_hf:
        score += 3
        details.append({"criterion": "Admitted for heart failure", "points": 3, "met": True, "value": "Yes"})
    else:
        details.append({"criterion": "Admitted for heart failure", "points": 0, "met": False, "value": "No"})

    # 9. QTc-prolonging drugs (+3 for 1 drug, +6 for >=2 drugs)
    QT_PROLONGING_DRUGS = [
        # Antiarrhythmics
        "amiodarone", "dofetilide", "dronedarone", "ibutilide", "procainamide", "quinidine",
        "sotalol", "disopyramide", "flecainide",
        # Antibiotics
        "azithromycin", "clarithromycin", "erythromycin", "fluconazole", "itraconazole",
        "ketoconazole", "voriconazole", "levofloxacin", "moxifloxacin", "ciprofloxacin",
        "gatifloxacin", "grepafloxacin", "sparfloxacin", "telithromycin", "pentamidine",
        "chloroquine", "hydroxychloroquine", "mefloquine", "atovaquone",
        # Antipsychotics
        "haloperidol", "chlorpromazine", "thioridazine", "pimozide", "droperidol",
        "mesoridazine", "ziprasidone", "quetiapine", "risperidone", "olanzapine",
        "iloperidone", "asenapine", "paliperidone", "sertindole", "sertindole",
        "aripiprazole", "clozapine", "lurasidone",
        # Antidepressants
        "citalopram", "escitalopram", "amitriptyline", "nortriptyline", "imipramine",
        "desipramine", "doxepin", "maprotiline", "venlafaxine", "mirtazapine",
        # Opioids
        "methadone", "buprenorphine",
        # GI
        "cisapride", "domperidone", "ondansetron", "granisetron", "dolasetron",
        # Antihistamines
        "hydroxyzine", "diphenhydramine", "terfenadine", "astemizole",
        # Sedatives/Anesthetics
        "propofol", "droperidol",
        # Others
        "tamoxifen", "tolterodine", "solifenacin", "alfuzosin", "sunitinib",
        "vandetanib", "nilotinib", "bosutinib", "lapatinib", "crizotinib",
        "donepezil", "galantamine", "tacrolimus", "sirolimus", " arsenic",
        "tocilizumab",
    ]

    qt_prolonging_meds_found = []
    for med in medications:
        med_lower = med.lower()
        for drug in QT_PROLONGING_DRUGS:
            if drug in med_lower:
                qt_prolonging_meds_found.append(med)
                break

    num_qt_drugs = len(qt_prolonging_meds_found)
    if num_qt_drugs >= 2:
        score += 6
        details.append({"criterion": ">= 2 QTc-prolonging drugs", "points": 6, "met": True,
                       "value": f"{num_qt_drugs} drugs: {', '.join(qt_prolonging_meds_found)}"})
    elif num_qt_drugs == 1:
        score += 3
        details.append({"criterion": "1 QTc-prolonging drug", "points": 3, "met": True,
                       "value": f"1 drug: {qt_prolonging_meds_found[0]}"})
    else:
        details.append({"criterion": "QTc-prolonging drugs", "points": 0, "met": False, "value": "None identified"})

    # Determine risk category
    if score <= 6:
        risk_category = "Low"
    elif score <= 10:
        risk_category = "Moderate"
    else:
        risk_category = "High"

    return {
        "tisdale_score": score,
        "risk_category": risk_category,
        "details": details,
        "medications": medications,
        "diagnoses": data.get("diagnoses", []),
    }


async def main():
    parser = argparse.ArgumentParser(description="Tisdale Risk Score for QT Prolongation")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR database")
    args = parser.parse_args()

    patient_id = args.patient_id
    print(f"=== Tisdale Risk Score for QT Prolongation ===")
    print(f"Patient ID: {patient_id}")
    print()

    # Fetch patient data
    data = await get_patient_data(patient_id)
    print(f"--- Patient Data ---")
    print(f"Age: {data.get('age', 'Unknown')}")
    print(f"Gender: {data.get('gender', 'Unknown')}")
    print(f"Potassium: {data.get('potassium', 'Unknown')} mEq/L")
    print(f"Admission QTc: {data.get('qtc', 'Unknown')} ms")
    print(f"Medications: {', '.join(data.get('medications', []))}")
    print(f"Diagnoses: {', '.join(data.get('diagnoses', []))}")
    print()

    # Calculate score
    result = calculate_tisdale_score(data)

    print(f"--- Scoring Breakdown ---")
    for d in result["details"]:
        status = "✓" if d["met"] else "✗"
        print(f"  {status} {d['criterion']}: {d['value']} → {d['points']} point(s)")
    print()
    print(f"--- Result ---")
    print(f"Total Tisdale Score: {result['tisdale_score']}")
    print(f"Risk Category: {result['risk_category']}")
    print()

    if result["risk_category"] == "Low":
        print("Interpretation: Low probability of QT prolongation.")
    elif result["risk_category"] == "Moderate":
        print("Interpretation: Moderate probability; close monitoring recommended.")
    else:
        print("Interpretation: High probability; consider alternative agents, aggressive electrolyte repletion, and frequent ECG monitoring.")


if __name__ == "__main__":
    asyncio.run(main())