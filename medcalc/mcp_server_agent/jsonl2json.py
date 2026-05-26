import json
import jsonlines

file_name = "task_118_1221_benchmark"

# 1. 读入 jsonl 文件并转换为列表
with jsonlines.open(f"./{file_name}.jsonl", "r") as reader:
    # reader 是一个迭代器，可以直接转换成 list
    data = list(reader)

# 2. 输出为普通的 json 文件
with open(f"./{file_name}.json", "w", encoding="utf-8") as f:
    # indent=4 可以让输出的 json 更具可读性
    json.dump(data, f, ensure_ascii=False, indent=4)