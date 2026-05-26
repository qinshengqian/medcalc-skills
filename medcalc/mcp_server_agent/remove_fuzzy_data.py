import os
import json
import asyncio
import argparse
import jsonlines

from tqdm import tqdm
from rich import print
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed

from agent.llm import MyOpenAILLM


class Args:
    """
    Configuration class to handle command-line arguments and system settings.
    """
    def parseargs(self):
        parser = argparse.ArgumentParser(description="M1-Env Agentic Hospital Simulation")
        
        parser.add_argument('--input_path', type=str, default="./tasks_5_1208.jsonl")
        parser.add_argument('--output_path', type=str, default="./tasks_5_1208_removed_fuzzy.jsonl")
        parser.add_argument("--max_workers", type=int, default=16)
        
        # # deepseek-v3.1
        # parser.add_argument('--model_name', type=str, default="deepseek-v3-ep")
        # parser.add_argument("--base_url", type=str, default="<MODEL_BASE_URL>")
        # parser.add_argument("--api_key", type=str, default="")
        
        # # deepseek-v3.1-fp8
        # parser.add_argument('--model_name', type=str, default="dsv3.1")
        # parser.add_argument("--base_url", type=str, default="<MODEL_BASE_URL>")
        # parser.add_argument("--api_key", type=str, default="<API_KEY>")
        
        # # qwen3-next
        # parser.add_argument('--model_name', type=str, default="qwen3-next")
        # parser.add_argument("--base_url", type=str, default="<MODEL_BASE_URL>")
        # parser.add_argument("--api_key", type=str, default="<API_KEY>")
        
        # gpt-5
        parser.add_argument('--model_name', type=str, default="gpt-5")
        parser.add_argument("--base_url", type=str, default="<MODEL_BASE_URL>")
        parser.add_argument("--api_key", type=str, default="<API_KEY>")
        
        
        self.pargs = parser.parse_args()
        
        # Map parsed arguments to class attributes
        for key, value in vars(self.pargs).items():
            setattr(self, key, value)

    def __init__(self) -> None:
        self.parseargs()
        
# Initialize global arguments
args = Args()  

def main(item: dict) -> None:
    llm = MyOpenAILLM(args.model_name, args.base_url, args.api_key)
    
    prompt = """
Please process the following medical question text by removing all direct personal information and specific data about the patient, while maintaining the core content of the question and the completeness of the medical discussion.

Processing requirements:
1. Remove all information that could identify the patient
2. Remove specific test values, dates, ages, and other numerical data
3. Convert specific medical history descriptions to general descriptions
4. Preserve the essence of the medical question and the logic of clinical decision-making
5. Maintain the original tone and purpose of the inquiry

Example input:
I'm reviewing a case for a patient with cirrhosis who we just found has a liver tumor, an HCC. We're considering surgery to remove it, but I'm really hesitant. His liver function isn't great to begin with, and I'm worried a big operation could push him over the edge into full decompensation. I need to get a solid handle on whether he can even tolerate a hepatectomy. Part of me thinks we should just go for it, but then I keep worrying about his heart—he's got some risk factors there too, and major surgery is a huge stressor. And on top of that, I'm concerned about his lungs post-op; he's a former smoker. We absolutely need to avoid a situation where we cause more problems than we solve. I'm trying to figure out the best path forward. Is resection even a safe option for him, or are we looking at a transplant evaluation instead? I really need some evidence-based risk stratification here—something more than just my clinical gut feeling. Can you walk me through how you'd assess his overall surgical risk? Whatever approach you take, make sure it's backed by proper calculations. This decision has to be rock-solid.

Expected output:
I'm reviewing a case for a patient with cirrhosis who has a liver tumor (HCC). We're considering surgery, but I'm hesitant. The patient's liver function is compromised, and I'm worried a major operation could lead to decompensation. I need to determine surgical tolerance for hepatectomy. I'm torn between proceeding with surgery and being cautious. The patient has cardiac risk factors, and major surgery poses significant stress. Additionally, there's a history of smoking, raising concerns about post-operative pulmonary complications. We need to avoid causing more harm than benefit. I'm trying to determine the optimal approach. Is resection a safe option, or should we consider transplant evaluation? I need evidence-based risk stratification beyond clinical intuition. Can you guide me through a comprehensive surgical risk assessment? The approach should be supported by proper calculations for a well-founded decision.

Please process the following text:
{INSERT_TEXT_HERE}
"""
    try:
        ans = asyncio.run(llm.generate(prompt
                           .replace("INSERT_TEXT_HERE", item["fuzzy_description"])))
        print(ans)
        item["removed_fuzzy"] = ans
    except Exception as e:
        print(f"{e}")
    
    
    with jsonlines.open(args.output_path, "a") as writer:
        writer.write(item)
    
    return
    
    
if __name__ == "__main__":
    
    with jsonlines.open(args.input_path) as reader:
        data = [obj for obj in reader]
    print(f"Total data size: {len(data)}")
    
    
    # --- Resume Logic ---
    # Check existing output file to skip already processed IDs
    processed_ids = []
    if os.path.exists(args.output_path):
        with jsonlines.open(args.output_path, "r") as reader:
            processed_ids = [obj["task_id"] for obj in reader]
    
    # Filter dataset to include only unprocessed items
    rest_data = [obj for obj in data if obj["task_id"] not in processed_ids]
    print(f"Remaining items to process: {len(rest_data)}")

    
    # --- Concurrent Execution ---
    # Use ThreadPoolExecutor to process data in parallel
    with ThreadPoolExecutor(max_workers = args.max_workers) as executor:
        futures = [executor.submit(main, d) for d in rest_data]

        # Iterate through completed futures with a progress bar
        for future in tqdm(as_completed(futures), total=len(rest_data)):
            try:
                future.result() 
            except Exception as e:
                # Log or print errors without stopping the entire batch
                print(f"Error processing data item: {e}")
                

