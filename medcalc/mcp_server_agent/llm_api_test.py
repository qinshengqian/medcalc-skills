import logging
import openai
import re
import time
import asyncio
from openai import AsyncOpenAI
from rich import print
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
    before_sleep_log
)


logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


class BaseLLM:
    def __init__(self, model_name, base_url, api_key) -> None:
        self.model_name = model_name
        self.base_url = base_url
        self.api_key = api_key
        
        self.client = AsyncOpenAI(
            base_url=self.base_url,
            api_key=self.api_key
        )
        
    async def generate(self, prompt: str) -> str:
        messages = [{"role": "user", "content": prompt}]
        response = await self._call_api_with_retry(messages)
        ans = response.choices[0].message.content
        return ans
    
    # 1. 定义带有重试装饰器的内部方法
    @retry(
        wait=wait_exponential(multiplier=1, min=1, max=30),
        stop=stop_after_attempt(8),
        retry=retry_if_exception_type((
            openai.InternalServerError,
            openai.APITimeoutError,
            openai.APIConnectionError,
            openai.RateLimitError
        )),
        before_sleep=lambda retry_state: logging.info(
            f"[BaseLLM] Retrying API call due to {retry_state.outcome.exception()}, "
            f"attempt #{retry_state.attempt_number}..."
        ),
        # 如果需要，可以抛出最后一次异常，而不是 RetryError
        reraise=True 
    )
    async def _call_api_with_retry(self, messages: list):
        """
        封装了重试逻辑的实际 API 调用方法
        """
        return await self.client.chat.completions.create(
            model=self.model_name,
            messages=messages,
            extra_body={
                "chat_template_kwargs": {"enable_thinking": True},
            },
        )
    
    async def test_api(self) -> str:
        print(f"\n--- Testing {self.__class__.__name__} Model {self.model_name}---")
        
        # 开始计时
        start_time = time.perf_counter()
        res = await self.generate("Hello, introduce yourself briefly.")
        # 结束计时
        end_time = time.perf_counter()
        elapsed_time = end_time - start_time
        
        print(f"Time taken: {elapsed_time:.4f} seconds") # 保留4位小数
        print(res)
        

class MyOpenAILLM(BaseLLM):
    pass


if __name__ == "__main__":
    
    llm = MyOpenAILLM(
        model_name="deepseek-v3-ep",
        base_url="<MODEL_BASE_URL>",
        api_key=""
    )
    
    asyncio.run(llm.test_api())