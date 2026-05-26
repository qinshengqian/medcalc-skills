import json
import jsonlines

# file_name = "task_3_v2_1214_calc4-10_gpt5"
# file_name = "task_1000_1219_for_train_gpt5"
file_name = "task_118_1221_benchmark"

with open(f"./{file_name}.json", "r") as file:
    res = json.loads(file.read())

with jsonlines.open(f"./{file_name}.jsonl", "w") as writer:
    writer.write_all(res)