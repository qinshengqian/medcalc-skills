import argparse
import json
import math
import os
import asyncio
from mymcp.manager import MCPManager


def parse_sql_result(raw):
    """Parse the result from run_read_only_sql MCP tool.

    The response format is typically:
    [{"sql_id": 0, "result": [<actual rows>]}]
    or just the rows as a list.
    """
    parsed = json.loads(raw) if isinstance(raw, str) else raw

    # If it's a list with sql_id/result structure
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]

    # If it's already a list of rows
    if isinstance(parsed, list):
        return parsed

    # If it's a dict with result key
    if isinstance(parsed, dict) and "result" in parsed:
        return parsed["result"]

    return parsed


async def get_patient_data(patient_id: str):
    """Retrieve gender, age, AFP, AFP-L3%, and DCP from EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get gender from patient_information
        gender_raw = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT gender FROM patient_information WHERE patient_id = '{patient_id}'"
            }
        )
        gender_rows = parse_sql_result(gender_raw)
        if not gender_rows:
            raise ValueError(f"No patient found with ID {patient_id}")
        gender = gender_rows[0].get("gender", None)

        # Get age from visit_inpatient
        age_raw = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": (
                    f"SELECT patient_age FROM visit_inpatient "
                    f"WHERE patient_id = '{patient_id}' "
                    f"ORDER BY admission_time DESC LIMIT 1"
                )
            }
        )
        age_rows = parse_sql_result(age_raw)
        if not age_rows:
            raise ValueError(f"No age data found for patient {patient_id}")
        age = age_rows[0].get("patient_age", None)

        # Get lab results for AFP, AFP-L3, DCP
        lab_raw = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": (
                    f"SELECT test_item_name, test_result FROM laboratory_result "
                    f"WHERE patient_id = '{patient_id}' "
                    f"AND (test_item_name ILIKE '%AFP%' OR test_item_name ILIKE '%DCP%' OR test_item_name ILIKE '%PIVKA%') "
                    f"ORDER BY report_time DESC"
                )
            }
        )
        lab_rows = parse_sql_result(lab_raw)

        afp = None
        afp_l3 = None
        dcp = None

        for row in lab_rows:
            item_name = row.get("test_item_name", "").lower()
            test_result = float(row.get("test_result", 0))

            # Match AFP-L3 first (more specific than AFP)
            if "afp-l3" in item_name or "afp_l3" in item_name:
                if afp_l3 is None:
                    afp_l3 = test_result
            elif "l3 fraction" in item_name or "l3%" in item_name:
                if afp_l3 is None:
                    afp_l3 = test_result
            elif "alpha-fetoprotein" in item_name or item_name.strip() == "afp":
                if afp is None:
                    afp = test_result
            elif "dcp" in item_name or "des-gamma" in item_name or "pivka" in item_name:
                if dcp is None:
                    dcp = test_result

        if afp is None:
            raise ValueError(f"AFP not found for patient {patient_id}")
        if afp_l3 is None:
            raise ValueError(f"AFP-L3 not found for patient {patient_id}")
        if dcp is None:
            raise ValueError(f"DCP not found for patient {patient_id}")

        return gender, age, afp, afp_l3, dcp

    finally:
        await manager.cleanup()


def calculate_galad(gender: str, age: int, afp: float, afp_l3: float, dcp: float):
    """Calculate GALAD score and HCC probability.

    Formula from Johnson et al. (2014) and Yang et al. (2018):
    GALAD = -10.37 + 1.92*Sex + 0.04*Age + 1.06*ln(AFP) + 1.42*ln(AFP-L3%) + 0.75*ln(DCP)
    Sex: Male=0, Female=1
    """
    sex_numeric = 0 if gender.lower() == "male" else 1

    galad_score = (
        -10.37
        + 1.92 * sex_numeric
        + 0.04 * age
        + 1.06 * math.log(afp)
        + 1.42 * math.log(afp_l3)
        + 0.75 * math.log(dcp)
    )

    hcc_probability = 1 / (1 + math.exp(-galad_score))

    return galad_score, hcc_probability


async def main_async(patient_id: str):
    """Main async function to compute GALAD score for a patient."""
    gender, age, afp, afp_l3, dcp = await get_patient_data(patient_id)

    print(f"Patient ID: {patient_id}")
    print(f"Gender: {gender}")
    print(f"Age: {age} years")
    print(f"AFP: {afp} ng/mL")
    print(f"AFP-L3: {afp_l3}%")
    print(f"DCP: {dcp} ng/mL")
    print()

    galad_score, hcc_probability = calculate_galad(gender, age, afp, afp_l3, dcp)

    print(f"GALAD Score: {galad_score:.2f}")
    print(f"Probability of HCC: {hcc_probability:.2%}")

    if galad_score > 0:
        print("Interpretation: High probability of HCC (>50%). Consider definitive imaging and multidisciplinary discussion.")
    else:
        print("Interpretation: Low probability of HCC (<=50%). Continued surveillance may be appropriate.")


def main():
    parser = argparse.ArgumentParser(description="GALAD Model for Hepatocellular Carcinoma (HCC)")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()