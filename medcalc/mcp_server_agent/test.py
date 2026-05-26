import re

sql_text = "SELECT * FROM admission_record WHERE patient_id = 'P002_024d4ec3';"

# 使用 re.split，匹配分号并在后面跟任意数量的空格
# [s.strip() for s in ... if s.strip()] 用于清洗空格和去除空元素
statements = [s.strip() + ";" for s in re.split(r';', sql_text) if s.strip()]

for i, stmt in enumerate(statements):
    print(f"语句 {i+1}: {stmt}")
