#!/usr/bin/env python3
"""
ACC/AHA Heart Failure Staging Calculator

Classifies patients into ACC/AHA HF stages (A through D) based on:
- Risk factors (Stage A)
- Structural/functional heart disease (Stage B)
- Current or prior HF symptoms with structural disease (Stage C)
- Advanced/refractory HF (Stage D)

Stages are progressive and do not regress.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def is_negated(text: str, keyword: str, window: int = 40) -> bool:
    """Check if a keyword is negated in the text by looking for negation words before it."""
    negation_words = ["no ", "not ", "without ", "denies ", "denied ", "negative ",
                      "absent ", "no new ", "no significant ", "none "]
    idx = text.find(keyword)
    if idx == -1:
        return False
    start = max(0, idx - window)
    preceding = text[start:idx]
    for neg in negation_words:
        if neg in preceding:
            return True
    return False


async def execute_sql(manager: MCPManager, query: str) -> list:
    """Execute a read-only SQL query via MCP."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    # Parse the result string
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except (json.JSONDecodeError, TypeError) as e:
            print(f"[DEBUG] JSON parse error: {e}")
            return []
    elif isinstance(result, list):
        parsed = result
    elif isinstance(result, dict):
        parsed = result
    else:
        return []

    # Handle the MCP SQL response format: [{"sql_id": 0, "result": [...actual data...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            data = first["result"]
            if isinstance(data, list):
                return data
            if isinstance(data, str):
                try:
                    return json.loads(data)
                except (json.JSONDecodeError, TypeError):
                    return []
        return parsed

    if isinstance(parsed, dict):
        if "result" in parsed:
            inner = parsed["result"]
            if isinstance(inner, list):
                return inner
            if isinstance(inner, str):
                try:
                    return json.loads(inner)
                except (json.JSONDecodeError, TypeError):
                    return []
        return [parsed]

    return []


async def get_patient_data(manager: MCPManager, patient_id: str) -> dict:
    """Gather all relevant patient data from EHR for staging."""
    data = {}

    adm_query = f"""
    SELECT chief_complaints, present_illness, past_medical_history,
           physical_examination, accessory_examination,
           admission_diagnosis, discharge_diagnosis
    FROM admission_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY create_time DESC LIMIT 3
    """
    data["admission_records"] = await execute_sql(manager, adm_query)

    exam_query = f"""
    SELECT exam_type, exam_item_name, exam_findings, exam_conclusion
    FROM examination_report
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY report_time DESC LIMIT 10
    """
    data["examination_reports"] = await execute_sql(manager, exam_query)

    diag_query = f"""
    SELECT diagnosis_name, main_flag, diagnosis_class_name
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY diagnosis_time DESC LIMIT 20
    """
    data["diagnostic_records"] = await execute_sql(manager, diag_query)

    lab_query = f"""
    SELECT test_item_name, test_result, unit, abnormal_flag
    FROM laboratory_result
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY report_time DESC LIMIT 30
    """
    data["lab_results"] = await execute_sql(manager, lab_query)

    return data


def assess_stage_a(data: dict) -> dict:
    """Stage A: At risk for HF - risk factors present but no structural disease or symptoms."""
    risk_factors = []

    for rec in data.get("admission_records", []):
        pmh = str(rec.get("past_medical_history", "")).lower()
        if "hypertension" in pmh or "borderline hypertension" in pmh:
            if not is_negated(pmh, "hypertension"):
                risk_factors.append("Hypertension/borderline hypertension")
        if "diabetes" in pmh:
            if not is_negated(pmh, "diabetes"):
                risk_factors.append("Diabetes mellitus")
        if "obesity" in pmh or "overweight" in pmh:
            if not is_negated(pmh, "obesity") and not is_negated(pmh, "overweight"):
                risk_factors.append("Obesity/overweight")
        if "coronary" in pmh or "cad" in pmh:
            if not is_negated(pmh, "coronary") and not is_negated(pmh, "cad"):
                risk_factors.append("Coronary artery disease")
        if "metabolic syndrome" in pmh:
            if not is_negated(pmh, "metabolic syndrome"):
                risk_factors.append("Metabolic syndrome")
        if "cardiotoxic" in pmh:
            if not is_negated(pmh, "cardiotoxic"):
                risk_factors.append("Cardiotoxic drug exposure")
        if "family history" in pmh and ("cardiomyopathy" in pmh or "heart failure" in pmh):
            risk_factors.append("Family history of cardiomyopathy")
        if "alcohol" in pmh:
            if not is_negated(pmh, "alcohol"):
                risk_factors.append("Excessive alcohol use")
        if "afib" in pmh or "atrial fibrillation" in pmh:
            if not is_negated(pmh, "afib") and not is_negated(pmh, "atrial fibrillation"):
                risk_factors.append("Atrial fibrillation")

    for rec in data.get("diagnostic_records", []):
        dname = str(rec.get("diagnosis_name", "")).lower()
        if "hypertension" in dname and "Hypertension/borderline hypertension" not in risk_factors:
            risk_factors.append("Hypertension/borderline hypertension")
        if "diabetes" in dname and "Diabetes mellitus" not in risk_factors:
            if not is_negated(dname, "diabetes"):
                risk_factors.append("Diabetes mellitus")
        if "obesity" in dname and "Obesity/overweight" not in risk_factors:
            risk_factors.append("Obesity/overweight")
        if ("coronary" in dname or "cad" in dname) and "Coronary artery disease" not in risk_factors:
            risk_factors.append("Coronary artery disease")
        if ("atrial fibrillation" in dname or "afib" in dname) and "Atrial fibrillation" not in risk_factors:
            risk_factors.append("Atrial fibrillation")

    risk_factors = list(dict.fromkeys(risk_factors))
    return {"met": len(risk_factors) > 0, "risk_factors": risk_factors}


def assess_stage_b(data: dict) -> dict:
    """Stage B: Pre-HF - structural heart disease or elevated filling pressures WITHOUT symptoms."""
    structural_evidence = []

    for rec in data.get("examination_reports", []):
        findings = str(rec.get("exam_findings", "")).lower()
        conclusion = str(rec.get("exam_conclusion", "")).lower()
        exam_name = str(rec.get("exam_item_name", "")).lower()
        exam_type = str(rec.get("exam_type", "")).lower()
        combined = findings + " " + conclusion

        # Echocardiogram findings
        if "echo" in exam_name or "ultrasound" in exam_type:
            # LVH
            if "lvh" in combined or "left ventricular hypertrophy" in combined or "concentric" in combined:
                if not is_negated(combined, "hypertrophy") and not is_negated(combined, "lvh"):
                    structural_evidence.append("Left ventricular hypertrophy (LVH)")
            # Enlarged LV
            if "enlarged left ventric" in combined or "left ventricular enlarg" in combined or "lv enlarg" in combined:
                if not is_negated(combined, "enlarged") and not is_negated(combined, "enlarg"):
                    structural_evidence.append("Left ventricular enlargement")
            # Wall motion abnormalities
            if "wall motion abnormal" in combined:
                if not is_negated(combined, "wall motion abnormal"):
                    structural_evidence.append("Wall motion abnormalities")
            # Diastolic dysfunction / elevated filling pressures
            if "diastolic dysfunction" in combined:
                if not is_negated(combined, "diastolic dysfunction"):
                    structural_evidence.append("Diastolic dysfunction")
            if "elevated" in combined and ("filling pressure" in combined or "filling pressures" in combined):
                if not is_negated(combined, "elevated"):
                    structural_evidence.append("Elevated filling pressures")
            # E/e' ratio
            if "e/e'" in combined or "e/e'" in combined:
                ee_match = re.search(r"e/e'[\s:]*(\d+\.?\d*)", combined)
                if ee_match:
                    ee_val = float(ee_match.group(1))
                    structural_evidence.append(f"Elevated E/e' ratio ({ee_val}) indicating increased filling pressures")
            # PCWP
            if "pcwp" in combined:
                if not is_negated(combined, "pcwp"):
                    pcwp_match = re.search(r"pcwp[\s:]*(\d+)", combined)
                    if pcwp_match:
                        pcwp_val = int(pcwp_match.group(1))
                        if pcwp_val > 12:
                            structural_evidence.append(f"Elevated PCWP ({pcwp_val} mmHg)")
            # EF assessment
            ef_match = re.search(r'ejection fraction[\s:]*(\d+)', combined)
            if not ef_match:
                ef_match = re.search(r'lvef[\s:]*(\d+)', combined)
            if not ef_match:
                ef_match = re.search(r'ef[\s:]*(\d+)', combined)
            if ef_match:
                ef_val = int(ef_match.group(1))
                if ef_val < 40:
                    structural_evidence.append(f"Reduced LVEF ({ef_val}%)")
                elif ef_val >= 50:
                    # Preserved EF with diastolic dysfunction is still structural disease
                    if "diastolic dysfunction" in combined or "elevated filling" in combined:
                        structural_evidence.append(f"Preserved LVEF ({ef_val}%) with diastolic dysfunction")
            # Valvular disease
            if ("stenosis" in combined or "regurgitation" in combined):
                if not is_negated(combined, "stenosis") and not is_negated(combined, "regurgitation"):
                    # Check if explicitly stated as not significant
                    if "no significant" in combined and ("valvular" in combined or "stenosis" in combined or "regurgitation" in combined):
                        pass  # Skip - no significant valvular disease
                    else:
                        structural_evidence.append("Valvular heart disease")
            # Pulmonary hypertension
            if "pulmonary hypertension" in combined:
                if not is_negated(combined, "pulmonary hypertension"):
                    structural_evidence.append("Pulmonary hypertension")
            if "pulmonary artery systolic pressure" in combined or "pasp" in combined:
                pasp_match = re.search(r'(?:pulmonary artery systolic pressure|pasp)[\s:]*(\d+)', combined)
                if pasp_match:
                    pasp_val = int(pasp_match.group(1))
                    if pasp_val > 35:
                        structural_evidence.append(f"Pulmonary hypertension (PASP {pasp_val} mmHg)")

        # Chest X-ray findings
        if "x-ray" in exam_name or "radiograph" in exam_name or "chest" in exam_name:
            if "cardiomegaly" in combined or ("cardiomediastinal" in combined and "enlarg" in combined):
                structural_evidence.append("Cardiomegaly on chest X-ray")

    # Check accessory examination in admission records
    for rec in data.get("admission_records", []):
        acc_exam = str(rec.get("accessory_examination", "")).lower()
        if "cardiomegaly" in acc_exam and "Cardiomegaly on chest X-ray" not in structural_evidence and "Cardiomegaly on imaging" not in structural_evidence:
            structural_evidence.append("Cardiomegaly on imaging")
        if "diastolic dysfunction" in acc_exam and "Diastolic dysfunction" not in structural_evidence:
            if not is_negated(acc_exam, "diastolic dysfunction"):
                structural_evidence.append("Diastolic dysfunction")
        if "elevated filling pressure" in acc_exam and "Elevated filling pressures" not in structural_evidence:
            if not is_negated(acc_exam, "elevated"):
                structural_evidence.append("Elevated filling pressures")
        if "pcwp" in acc_exam and not any("PCWP" in e for e in structural_evidence):
            if not is_negated(acc_exam, "pcwp"):
                pcwp_match = re.search(r'pcwp[\s:]*(\d+)', acc_exam)
                if pcwp_match:
                    pcwp_val = int(pcwp_match.group(1))
                    if pcwp_val > 12:
                        structural_evidence.append(f"Elevated PCWP ({pcwp_val} mmHg) on echocardiogram")
        if ("lvef" in acc_exam or "ejection fraction" in acc_exam) and not any("LVEF" in e for e in structural_evidence):
            ef_match = re.search(r'(?:lvef|ejection fraction)[\s:]*(\d+)', acc_exam)
            if ef_match:
                ef_val = int(ef_match.group(1))
                if ef_val < 40:
                    structural_evidence.append(f"Reduced LVEF ({ef_val}%)")
                elif ef_val >= 50:
                    structural_evidence.append(f"Preserved LVEF ({ef_val}%) with diastolic dysfunction")

    structural_evidence = list(dict.fromkeys(structural_evidence))
    return {"met": len(structural_evidence) > 0, "structural_evidence": structural_evidence}


def assess_stage_c(data: dict) -> dict:
    """Stage C: Symptomatic HF - structural disease WITH current or prior HF symptoms/signs."""
    symptom_evidence = []
    sign_evidence = []

    for rec in data.get("admission_records", []):
        cc = str(rec.get("chief_complaints", "")).lower()
        pi = str(rec.get("present_illness", "")).lower()
        pe = str(rec.get("physical_examination", "")).lower()
        combined_symptoms = cc + " " + pi

        # Symptoms
        if "dyspnea" in combined_symptoms or "shortness of breath" in combined_symptoms or "sob" in combined_symptoms:
            symptom_evidence.append("Dyspnea/shortness of breath")
        if "orthopnea" in combined_symptoms:
            symptom_evidence.append("Orthopnea")
        if "pnd" in combined_symptoms or "paroxysmal nocturnal" in combined_symptoms:
            symptom_evidence.append("Paroxysmal nocturnal dyspnea (PND)")
        if ("edema" in combined_symptoms or "swelling" in combined_symptoms) and not is_negated(combined_symptoms, "edema"):
            symptom_evidence.append("Peripheral edema")
        if "fatigue" in combined_symptoms or "exercise intolerance" in combined_symptoms:
            symptom_evidence.append("Fatigue/exercise intolerance")
        if "weight gain" in combined_symptoms:
            symptom_evidence.append("Weight gain (fluid retention)")
        if "nocturnal cough" in combined_symptoms:
            symptom_evidence.append("Nocturnal cough")

        # Signs on physical exam
        if "jvd" in pe or "jugular venous disten" in pe or "jugular venous" in pe:
            if not is_negated(pe, "jvd") and not is_negated(pe, "jugular"):
                sign_evidence.append("Jugular venous distension (JVD)")
        if "rales" in pe or "crackles" in pe:
            if not is_negated(pe, "rales") and not is_negated(pe, "crackles"):
                sign_evidence.append("Pulmonary rales/crackles")
        if "edema" in pe and not is_negated(pe, "edema"):
            sign_evidence.append("Peripheral edema on exam")
        if "s3" in pe or "third heart sound" in pe:
            if not is_negated(pe, "s3") and not is_negated(pe, "third heart sound"):
                sign_evidence.append("S3 gallop")
        if "hepatomegaly" in pe or "hepatojugular" in pe:
            sign_evidence.append("Hepatomegaly/hepatojugular reflux")
        if "ascites" in pe:
            sign_evidence.append("Ascites")

    # Check diagnostic records for HF diagnosis
    hf_diagnosed = False
    hf_type = ""
    for rec in data.get("diagnostic_records", []):
        dname = str(rec.get("diagnosis_name", "")).lower()
        if "heart failure" in dname or ("hf" in dname.split() and "hfpef" not in dname and "hfref" not in dname) or "hfpef" in dname or "hfref" in dname or "hfmr" in dname:
            hf_diagnosed = True
            hf_type = rec.get("diagnosis_name", "")
            break

    symptom_evidence = list(dict.fromkeys(symptom_evidence))
    sign_evidence = list(dict.fromkeys(sign_evidence))
    all_evidence = symptom_evidence + sign_evidence

    return {
        "met": len(all_evidence) > 0 and hf_diagnosed,
        "symptom_evidence": all_evidence,
        "hf_diagnosed": hf_diagnosed,
        "hf_type": hf_type
    }


def assess_stage_d(data: dict) -> dict:
    """Stage D: Advanced HF - refractory symptoms requiring specialized interventions."""
    advanced_evidence = []

    for rec in data.get("admission_records", []):
        combined = " ".join([
            str(rec.get("present_illness", "")),
            str(rec.get("admission_diagnosis", "")),
            str(rec.get("discharge_diagnosis", ""))
        ]).lower()

        if "refractory" in combined:
            advanced_evidence.append("Refractory heart failure")
        if "inotrope" in combined or "inotropic" in combined or "dobutamine" in combined or "milrinone" in combined:
            advanced_evidence.append("Inotropic support required")
        if "lvad" in combined or "ventricular assist" in combined:
            advanced_evidence.append("LVAD/ventricular assist device")
        if "transplant" in combined:
            advanced_evidence.append("Heart transplant consideration")
        if "cachexia" in combined:
            advanced_evidence.append("Cardiac cachexia")
        if "palliative" in combined or "hospice" in combined:
            advanced_evidence.append("Palliative/hospice care")

    for rec in data.get("diagnostic_records", []):
        dname = str(rec.get("diagnosis_name", "")).lower()
        if "advanced" in dname and "heart failure" in dname:
            advanced_evidence.append("Advanced heart failure diagnosis")
        if "stage d" in dname:
            advanced_evidence.append("Stage D heart failure diagnosis")

    advanced_evidence = list(dict.fromkeys(advanced_evidence))
    return {"met": len(advanced_evidence) > 0, "advanced_evidence": advanced_evidence}


def determine_stage(data: dict) -> dict:
    """Determine the ACC/AHA HF stage based on all gathered data."""
    stage_a = assess_stage_a(data)
    stage_b = assess_stage_b(data)
    stage_c = assess_stage_c(data)
    stage_d = assess_stage_d(data)

    if stage_d["met"]:
        stage = "D"
        stage_description = "Advanced Heart Failure"
    elif stage_c["met"]:
        stage = "C"
        stage_description = "Symptomatic Heart Failure"
    elif stage_b["met"]:
        stage = "B"
        stage_description = "Pre-Heart Failure (structural disease without symptoms)"
    elif stage_a["met"]:
        stage = "A"
        stage_description = "At Risk for Heart Failure"
    else:
        stage = "A"
        stage_description = "At Risk for Heart Failure (no identified risk factors)"

    reasoning_parts = []
    if stage_a["risk_factors"]:
        reasoning_parts.append(f"Stage A risk factors present: {'; '.join(stage_a['risk_factors'])}")
    if stage_b["structural_evidence"]:
        reasoning_parts.append(f"Stage B structural/functional evidence: {'; '.join(stage_b['structural_evidence'])}")
    if stage_c["symptom_evidence"] or stage_c["hf_diagnosed"]:
        if stage_c["symptom_evidence"]:
            reasoning_parts.append(f"Stage C symptoms/signs: {'; '.join(stage_c['symptom_evidence'])}")
        if stage_c["hf_diagnosed"]:
            reasoning_parts.append(f"HF formally diagnosed: {stage_c['hf_type']}")
    if stage_d["advanced_evidence"]:
        reasoning_parts.append(f"Stage D advanced features: {'; '.join(stage_d['advanced_evidence'])}")

    reasoning = " | ".join(reasoning_parts)

    return {
        "stage": stage,
        "stage_description": stage_description,
        "risk_factors": stage_a["risk_factors"],
        "structural_evidence": stage_b["structural_evidence"],
        "symptom_evidence": stage_c["symptom_evidence"],
        "hf_type": stage_c.get("hf_type", ""),
        "advanced_evidence": stage_d["advanced_evidence"],
        "reasoning": reasoning
    }


async def main():
    parser = argparse.ArgumentParser(description="ACC/AHA Heart Failure Staging Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()

    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        data = await get_patient_data(manager, patient_id)
        result = determine_stage(data)

        print("=" * 60)
        print("ACC/AHA HEART FAILURE STAGING RESULT")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print(f"\nStage: {result['stage']} - {result['stage_description']}")
        print(f"\nStage A Risk Factors: {', '.join(result['risk_factors']) if result['risk_factors'] else 'None identified'}")
        print(f"Stage B Structural Evidence: {', '.join(result['structural_evidence']) if result['structural_evidence'] else 'None identified'}")
        print(f"Stage C Symptom/Sign Evidence: {', '.join(result['symptom_evidence']) if result['symptom_evidence'] else 'None identified'}")
        if result.get('hf_type'):
            print(f"HF Diagnosis: {result['hf_type']}")
        print(f"Stage D Advanced Evidence: {', '.join(result['advanced_evidence']) if result['advanced_evidence'] else 'None identified'}")
        print(f"\nClinical Reasoning: {result['reasoning']}")
        print("=" * 60)

        print("\nJSON_OUTPUT:")
        print(json.dumps(result, indent=2, ensure_ascii=False))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())