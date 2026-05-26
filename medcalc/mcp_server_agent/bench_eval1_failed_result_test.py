import json
import jsonlines


model_name = "gpt-5"
# model_name = "deepseek-v3-ep"
# model_name = "dsv3.1"
# model_name = "Qwen3-235B-A22B_think"
# model_name = "gpt-oss-120b-bf16"
# model_name = "Qwen3-VL-235B-A22B-Instruct"
# model_name = "gemini-2.5-pro"
# model_name = "qwen2.5-72b"
# model_name = "gemini-3-pro-preview"
# model_name = "Qwen3-235B-A22B"
with jsonlines.open(f"../../outputs/bench_118/{model_name}_results.jsonl") as reader:
    data = [obj for obj in reader]
    
    
    
    
# for obj in data:
#     if obj["task_id"] == "medical_workflow_002_e266f3ba":
#         # print(obj["failed_response"])
#         json.loads(obj["failed_response"].strip())
        
        
# ids = []
# results = []
# for obj in data:
#     if obj["task_id"] not in ids:
#         ids.append(obj["task_id"])
#         results.append(obj)
#     else:
#         continue
# with jsonlines.open(f"../../outputs/bench_118/{model_name}_results.jsonl", "w") as writer:
#     writer.write_all(results)




results = []
for obj in data:
    if obj["process_success"] == 1:
        results.append(obj)
    else:
        continue
with jsonlines.open(f"../../outputs/bench_118/{model_name}_results.jsonl", "w") as writer:
    writer.write_all(results)
        

        


