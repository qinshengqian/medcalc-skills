


################################################################################
#                                                                              #
#                             🚀 CZ模型测试 🚀                                   #
#                                                                              #
################################################################################
# 10
python run.py \
    --model_name "Qwen3-235B-A22B" \
    --think_switch 1 \
    --base_url "<MODEL_BASE_URL>" \
    --api_key "<API_KEY>" 

# 9
python run.py \
    --model_name "Qwen3-235B-A22B" \
    --think_switch -1 \
    --base_url "<MODEL_BASE_URL>" \
    --api_key "<API_KEY>" 

# 8
python run.py \
    --model_name "qwen2.5-72b" \
    --base_url "<MODEL_BASE_URL>" \
    --api_key "<API_KEY>"

# 7
python run.py \
    --model_name "Qwen3-VL-235B-A22B-Instruct" \
    --base_url "<MODEL_BASE_URL>" \
    --api_key "<API_KEY>"

# 6
python run.py \
    --model_name "dsv3.1" \
    --base_url "<MODEL_BASE_URL>" \
    --api_key "<API_KEY>" 

# 5
python run.py \
    --model_name "deepseek-v3-ep" \
    --base_url "<MODEL_BASE_URL>" \
    --api_key ""

python run.py \
    --model_name "deepseek-r1-0528" \
    --base_url "<MODEL_BASE_URL>" \
    --api_key "" --llm_api_test

# 4
python run.py \
    --model_name "gpt-oss-120b-bf16" \
    --base_url "<MODEL_BASE_URL>" \
    --api_key "<API_KEY>" 

################################################################################
#                                                                              #
#                               🚀 闭源API测试 🚀                                #
#                                                                              #
################################################################################
python run.py \
    --model_name "gpt-5" \
    --base_url "<MODEL_BASE_URL>" \
    --api_key "<API_KEY>" 

# 3
python run.py \
    --model_name "gpt-5" \
    --base_url "<MODEL_BASE_URL>" \
    --api_key "<API_KEY>" 
    # --llm_api_test 

# 7
python run.py \
    --model_name "gemini-2.5-pro" \
    --base_url "<MODEL_BASE_URL>" \
    --api_key "<API_KEY>" 
    # --llm_api_test 

# 6
python run.py \
    --model_name "gemini-3-pro-preview" \
    --base_url "<MODEL_BASE_URL>" \
    --api_key "<API_KEY>"
    # --llm_api_test 

# 2
python run.py \
    --model_name "claude-sonnet-4-5" \
    --base_url "http://0.0.0.0:4000/v1" \
    --api_key "" --llm_api_test 
    
# 3
python run.py \
    --model_name "claude-opus-4-5" \
    --base_url "http://0.0.0.0:4000/v1" \
    --api_key "" --llm_api_test 
    
# grok-4.1
################################################################################
#                                                                              #
#                             🚀 中大模型自部测试 🚀                              #
#                                                                              #
################################################################################

python run.py \
    --model_name "Qwen3-30B-A3B-Instruct-2507-FP8" \
    --base_url "<MODEL_BASE_URL>" \
    --api_key "<API_KEY>" 

python run.py \
    --model_name "Qwen3-Next-80B-A3B-Thinking"\
    --base_url "<MODEL_BASE_URL>"\
    --api_key "<API_KEY>"

# 10
python run.py \
    --model_name "Qwen3-Next-80B-A3B-Instruct"\
    --base_url "<MODEL_BASE_URL>"\
    --api_key "<API_KEY>"

# 10
python run.py \
    --model_name "Qwen3-32B"\
    --think_switch 1 \
    --base_url "<MODEL_BASE_URL>"\
    --api_key "<API_KEY>"

# 9 
python run.py \
    --model_name "Qwen3-32B"\
    --think_switch -1 \
    --base_url "<MODEL_BASE_URL>"\
    --api_key "<API_KEY>" \
    --llm_api_test

python run.py \
    --model_name "Qwen3-30B-A3B-Instruct-2507"\
    --base_url "<MODEL_BASE_URL>"\
    --api_key "<API_KEY>"

# 10
python run.py \
    --model_name "Llama-3.3-70B-Instruct"\
    --base_url "<MODEL_BASE_URL>"\
    --api_key "<API_KEY>"

# 9
python run.py \
    --model_name "Llama-3.1-70B-Instruct"\
    --base_url "<MODEL_BASE_URL>"\
    --api_key "<API_KEY>" 
    --llm_api_test

# 8
python run.py \
    --model_name "Llama-4-Scout-17B-16E-Instruct"\
    --base_url "<MODEL_BASE_URL>"\
    --api_key "MbWgO5VNyuO+bifkHYxucDpWvqUM8egT7In4Tw+D+m0=" 
    --llm_api_test

# 8
python run.py \
    --model_name "Qwen3-30B-A3B-Thinking-2507"\
    --base_url "<MODEL_BASE_URL>"\
    --api_key "<API_KEY>" 
    --llm_api_test

# 10
python run.py \
    --model_name "Qwen3-235B-A22B-Instruct-2507"\
    --base_url "<MODEL_BASE_URL>"\
    --api_key "<API_KEY>"  
    --llm_api_test

# 9
python run.py \
    --model_name "Qwen3-235B-A22B-Thinking-2507"\
    --base_url "<MODEL_BASE_URL>"\
    --api_key "<API_KEY>" 
    --llm_api_test

# 8
python run.py \
    --model_name "GLM-4.7"\
    --base_url "<MODEL_BASE_URL>"\
    --api_key "MbWgO5VNyuO+bifkHYxucDpWvqUM8egT7In4Tw+D+m0=" 
    --llm_api_test

# 10
python run.py \
    --model_name "GLM-4.5"\
    --base_url "<MODEL_BASE_URL>"\
    --api_key "MbWgO5VNyuO+bifkHYxucDpWvqUM8egT7In4Tw+D+m0=" 
    --llm_api_test

python run.py \
    --model_name "MiMo-V2-Flash"\
    --base_url "<MODEL_BASE_URL>"\
    --api_key "<API_KEY>" 
    --llm_api_test

# 8
python run.py \
    --model_name "Kimi-K2-Thinking"\
    --base_url "<MODEL_BASE_URL>"\
    --api_key "MbWgO5VNyuO+bifkHYxucDpWvqUM8egT7In4Tw+D+m0="
     --llm_api_test

# 7
python run.py \
    --model_name "Kimi-K2-Instruct"\
    --base_url "<MODEL_BASE_URL>"\
    --api_key "MbWgO5VNyuO+bifkHYxucDpWvqUM8egT7In4Tw+D+m0=" 
     --llm_api_test

################################################################################
#                                                                              #
#                               🚀 小模型自部测试 🚀                              #
#                                                                              #
################################################################################

# 8
python run.py \
    --model_name "medgemma-27b-it"\
    --base_url "<MODEL_BASE_URL>"\
    --api_key "<API_KEY>" 
    --llm_api_test

# 4
python run.py \
    --model_name "medgemma-4b-it"\
    --base_url "<MODEL_BASE_URL>"\
    --api_key "<API_KEY>" 
    --llm_api_test

# 7
python run.py \
    --model_name "Baichuan-M2-32B"\
    --base_url "<MODEL_BASE_URL>"\
    --api_key "<API_KEY>" 
    --llm_api_test

    
python run.py \
    --model_name "Qwen3-8B"\
    --base_url "<MODEL_BASE_URL>"\
    --api_key "<API_KEY>"

python run.py \
    --model_name "Qwen2.5-7B-Instruct"\
    --base_url "<MODEL_BASE_URL>"\
    --api_key "<API_KEY>"

# 8
python run.py \
    --model_name "Qwen3-4B-Instruct-2507"\
    --base_url "<MODEL_BASE_URL>"\
    --api_key "<API_KEY>"

python run.py \
    --model_name "Qwen2.5-7B-Instruct-1M"\
    --base_url "<MODEL_BASE_URL>"\
    --api_key "<API_KEY>"

# 7
python run.py \
    --model_name "1225_0.1data_qwen3-4b-2507"\
    --base_url "<MODEL_BASE_URL>"\
    --api_key "<API_KEY>" 
    --llm_api_test

# 6
python run.py \
    --model_name "1228_data_qwen3-4b-2507"\
    --base_url "<MODEL_BASE_URL>"\
    --api_key "<API_KEY>" 
    --llm_api_test


# 7
python run.py \
    --model_name "1228_data_v2_qwen3-4b-2507"\
    --base_url "<MODEL_BASE_URL>"\
    --api_key "<API_KEY>" 
    --llm_api_test


python run.py \
    --model_name "0103_fulldata_qwen3-30b"\
    --base_url "<MODEL_BASE_URL>"\
    --api_key "<API_KEY>" 
    --llm_api_test
