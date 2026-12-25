import logging
import openai
import re
import json
import time
import httpx
from typing import List, Dict, Union
from openai import AsyncOpenAI
from rich import print
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
    before_sleep_log
)


def _wrap_to_messages(payload):
    """Accept either a chat-list (List[Dict[role,content]]) or a raw prompt
    string and return a chat-list. Used by generate_json so the same judge
    can call it with a single-prompt str (step04 evaluation.py style)."""
    if isinstance(payload, str):
        return [{'role': 'user', 'content': payload}]
    return payload


logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


class BaseLLM:
    def __init__(self, model_name, base_url, api_key, think_switch=0, judge_mode=False) -> None:
        self.model_name = model_name
        self.base_url = base_url
        self.api_key = api_key

        self.think_switch = think_switch
        self.judge_mode = judge_mode

        self.client = AsyncOpenAI(
            base_url=self.base_url,
            api_key=self.api_key
        )

    async def _generate_judge(self, messages: List[Dict]) -> str:
        """judge_mode: no response_format=json_object, no think stripping."""
        try:
            response = await self._call_api_with_retry(messages)
        except Exception as e:
            logger.error(f"[BaseLLM] Judge call failed after retries: {e}")
            return f" [BaseLLM] Error: {e}"

        ans = response.choices[0].message.content
        if ans is None:
            return ""
        return ans

    async def generate(self, messages: List[Dict]) -> str:
        """
        Generate response from LLM given a list of messages.

        Args:
            messages: List of message dicts with 'role' and 'content' keys.
                      e.g. [{"role": "system", "content": "..."}, {"role": "user", "content": "..."}]

        Returns:
            The LLM response content as string.
        """
        if self.judge_mode:
            return await self._generate_judge(messages)

        json_retries = 0
        while json_retries < 5:
            try:
                response = await self._call_api_with_retry(messages)
                # print(response)
            except Exception as e:
                logger.error(f"[BaseLLM] Failed after retries: {e}")
                return f" [BaseLLM] Error: {e}"

            ans = response.choices[0].message.content
            if "ॠ" in ans and "ITableView" in ans:
                ans = re.sub('ॠ.*ITableView', '', ans, flags=re.DOTALL).strip()
            elif "ITableView" in ans:
                ans = re.sub('.*ITableView', '', ans, flags=re.DOTALL).strip()
            # 去除 <think>...</think> 及其之前的所有字符
            think_end = ans.find('</think>')
            if think_end != -1:
                ans = ans[think_end + len('</think>'):].strip()
            # 尽管命令了json格式，但是有的模型还是会生成额外的文本。
            # 为了评估llm的性能而不是单纯的被格式妨碍，这里进行更严格的筛选
            # 直接按照json的开头进行筛选，因为"thought"是必有的字段
            elif re.search(r'\{\s*"thought":', ans):
                match = re.search(r'\{\s*"thought":', ans)
                # 从匹配到的起始位置（即 { 的位置）开始截取
                ans = ans[match.start():]

            try:
                cleaned = ans.strip().replace("```json", "").replace("```", "").strip()
                cleaned = json.loads(cleaned)

                return ans
            except json.JSONDecodeError:
                # 尝试严格模式解析（允许控制字符）
                try:
                    cleaned = json.loads(cleaned, strict=False)
                    return ans
                except Exception:
                    pass
                json_retries += 1
                logger.info(
                    f"[BaseLLM] Failed When Jsonized attempt #{json_retries}..."
                )

        logger.info(f"[BaseLLM] Failed When Jsonized after attempting 5 times. Return the wrong test:\n{ans}")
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
        before_sleep=lambda retry_state: logger.info(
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
        if self.judge_mode:
            return await self.client.chat.completions.create(
                model=self.model_name,
                messages=messages,
                extra_body={
                    "chat_template_kwargs": {"enable_thinking": False},
                },
            )

        if self.think_switch == 0:
            ans = await self.client.chat.completions.create(
                model=self.model_name,
                messages=messages,
                response_format={"type": "json_object"}
            )
        elif self.think_switch == 1:
            ans = await self.client.chat.completions.create(
                model=self.model_name,
                messages=messages,
                response_format={"type": "json_object"},
                extra_body={
                    "chat_template_kwargs": {"enable_thinking": True},
                }
            )
        elif self.think_switch == -1:
            ans = await self.client.chat.completions.create(
                model=self.model_name,
                messages=messages,
                response_format={"type": "json_object"},
                extra_body={
                    "chat_template_kwargs": {"enable_thinking": False},
                }
            )

        return ans

    async def test_api(self) -> str:
        print(f"\n--- Testing {self.__class__.__name__} Model {self.model_name}---")

        # 开始计时
        start_time = time.perf_counter()
        messages = [{"role": "user", "content": "Hello, introduce yourself briefly."}]
        res = await self.generate(messages)
        # 结束计时
        end_time = time.perf_counter()
        elapsed_time = end_time - start_time

        print(f"Time taken: {elapsed_time:.4f} seconds") # 保留4位小数
        print(res)

    async def generate_json(self, prompt) -> str:
        """Public: try generate -> parse JSON, return cleaned string. Returns
        '' if JSON-parse retries exhaust, None on unexpected error.
        Accepts either a single-prompt str (step04 evaluation.py style) or a
        chat-list. Wraps str → [{role:user, content:prompt}] internally."""
        try:
            return await self._generate_json_logic(prompt)
        except json.JSONDecodeError as e:
            logger.error(f"[BaseLLM] Failed to parse JSON after 10 attempts: {e}")
            return ""
        except Exception as e:
            logger.error(f"[BaseLLM] Unexpected error in generate_json: {e}")
            return None

    @retry(
        stop=stop_after_attempt(10),
        retry=retry_if_exception_type(json.JSONDecodeError),
        before_sleep=lambda retry_state: logger.warning(
            f"[BaseLLM] JSON Parse failed. Retrying generation attempt #{retry_state.attempt_number}..."
        ),
        reraise=True,
    )
    async def _generate_json_logic(self, prompt) -> str:
        messages = _wrap_to_messages(prompt)
        ans = await self.generate(messages)
        if ans is None:
            # Server returned content=None (e.g. Qwen3.x thinking ran out of
            # max_tokens before producing the final answer). Treat as a JSON
            # decode failure so the @retry kicks in.
            raise json.JSONDecodeError("content=None from upstream", "", 0)
        cleaned_ans = ans.strip().replace("```json", "").replace("```", "").strip()
        json.loads(cleaned_ans)  # raises JSONDecodeError → triggers retry
        return cleaned_ans

    async def close(self):
        try:
            await self.client.close()
        except Exception:
            pass


class MyOpenAILLM(BaseLLM):
    pass


class AnthropicLLM:
    """支持 Anthropic 原生 API 格式的 LLM 类"""

    def __init__(self, model_name: str, base_url: str, api_key: str = "", headers: Dict = None, max_tokens: int = 4096) -> None:
        self.model_name = model_name
        self.base_url = base_url.rstrip('/')
        self.api_key = api_key
        self.max_tokens = max_tokens

        # 默认 headers
        self.headers = {
            "Content-Type": "application/json",
        }
        if headers:
            self.headers.update(headers)

    async def generate(self, messages: List[Dict]) -> str:
        """
        Generate response from LLM given a list of messages.

        Args:
            messages: List of message dicts with 'role' and 'content' keys.
                      e.g. [{"role": "system", "content": "..."}, {"role": "user", "content": "..."}]

        Returns:
            The LLM response content as string.
        """
        json_retries = 0
        while json_retries < 5:
            try:
                response = await self._call_api(messages)
            except Exception as e:
                logger.error(f"[AnthropicLLM] Failed after retries: {e}")
                return f" [AnthropicLLM] Error: {e}"

            # 解析 Anthropic 格式的响应
            try:
                result = response.json()
                if "content" in result and len(result["content"]) > 0:
                    ans = result["content"][0].get("text", "")
                else:
                    ans = ""
            except Exception as e:
                logger.error(f"[AnthropicLLM] Failed to parse response: {e}")
                return f" [AnthropicLLM] Error: Failed to parse response"

            # 清理响应文本
            if "ॠ" in ans and "ITableView" in ans:
                ans = re.sub('ॠ.*ITableView', '', ans, flags=re.DOTALL).strip()
            elif "ITableView" in ans:
                ans = re.sub('.*ITableView', '', ans, flags=re.DOTALL).strip()
            elif re.search(r'\{\s*"thought":', ans):
                match = re.search(r'\{\s*"thought":', ans)
                ans = ans[match.start():]

            try:
                cleaned = ans.strip().replace("```json", "").replace("```", "").strip()
                cleaned = json.loads(cleaned)
                return ans
            except json.JSONDecodeError:
                # 尝试严格模式解析（允许控制字符）
                try:
                    cleaned = json.loads(cleaned, strict=False)
                    return ans
                except Exception:
                    pass
                json_retries += 1
                logger.info(
                    f"[AnthropicLLM] Failed When Jsonized, attempt #{json_retries}..."
                )

        logger.info(f"[AnthropicLLM] Failed When Jsonized after attempting 5 times. Return the wrong text:\n{ans}")
        return ans

    async def _call_api(self, messages: list):
        """
        调用 Anthropic API
        """
        # 分离 system message 和其他 messages
        system_message = ""
        anthropic_messages = []

        for msg in messages:
            if msg["role"] == "system":
                system_message = msg["content"]
            else:
                anthropic_messages.append({
                    "role": msg["role"],
                    "content": msg["content"]
                })

        payload = {
            "model": self.model_name,
            "max_tokens": self.max_tokens,
            "messages": anthropic_messages
        }

        if system_message:
            payload["system"] = system_message

        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(
                f"{self.base_url}/messages",
                headers=self.headers,
                json=payload
            )
            response.raise_for_status()
            return response

    async def test_api(self) -> str:
        print(f"\n--- Testing {self.__class__.__name__} Model {self.model_name}---")

        start_time = time.perf_counter()
        messages = [{"role": "user", "content": "Hello, introduce yourself briefly."}]
        res = await self.generate(messages)
        end_time = time.perf_counter()
        elapsed_time = end_time - start_time

        print(f"Time taken: {elapsed_time:.4f} seconds")
        print(res)
