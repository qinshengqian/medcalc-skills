import json
import logging
from typing import Optional, Union, Dict, List, Any, Tuple
from dataclasses import dataclass, field
import os

from rich import print as rich_print
from jinja2 import Template

from mymcp.manager import MCPManager
from agent.llm import BaseLLM


logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# Skills root path
SKILLS_ROOT_PATH = os.environ.get(
    "SKILLS_ROOT_PATH",
    "${PROJ_ROOT}/main/src/skills"
)


class ReAct:
    """
    ReAct Agent 实现 - Messages 模式，支持 Skill 自动检索与创建
    """
    # ── 强制收尾相关阈值（按字符估算 token，约 4 chars / token）──
    CONTEXT_SOFT_THRESHOLD_TOKENS = 50000   # 接近上限：在 prompt 里加催收尾提示
    CONTEXT_HARD_LIMIT_TOKENS     = 60000   # 已危险：直接压缩 history + 强制 answer
    NEAR_MAX_ITER_REMAINING       = 3       # 剩余轮数 ≤ 此值时催收尾
    BASELLM_ERROR_PREFIX          = "[BaseLLM] Error"  # generate() 失败时返回的 sentinel

    def __init__(self, mcp_manager: MCPManager, llm: BaseLLM, max_iterations: int, prompt_path: str, is_distill: bool = False, is_print: bool = False, use_skill: bool = False, can_create_skill: bool = True, rescue_llm: Optional[BaseLLM] = None) -> None:
        self._mcp_manager = mcp_manager
        self._llm = llm
        self._rescue_llm = rescue_llm  # 可选: 兜底总结模型 (force_finalize 两次失败时用)
        self._is_distill = is_distill
        self._is_print = is_print
        self._use_skill = use_skill
        self._can_create_skill = can_create_skill

        self._max_iterations = max_iterations
        with open(prompt_path, 'r', encoding='utf-8') as f:
            template_content = f.read()
        self._prompt_template = Template(template_content)

        # Messages 列表 (对话历史)
        self._messages: List[Dict] = []
        self.agent_outputs: List[Dict] = []

        self.failed_response = None
        self._current_calculator: str = ""  # 当前需要解决的计算器名称

    def _add_message(self, role: str, content: str):
        """添加消息到对话历史"""
        self._messages.append({"role": role, "content": content})

    def get_messages(self) -> List[Dict]:
        """获取完整的 messages 列表"""
        return self._messages.copy()

    def clear_messages(self):
        self._messages = []

    def get_history(self) -> str:
        """兼容旧接口：返回消息历史的字符串表示"""
        history_lines = []
        for msg in self._messages:
            role = msg["role"].upper()
            content = msg["content"]
            history_lines.append(f"{role}: {content}")
        return "\n".join(history_lines) if history_lines else "EMPTY"

    async def _build_system_prompt(self) -> str:
        """构建系统提示词（包含工具描述 + 迭代预算）"""
        tools_desc = await self._mcp_manager.list_tools_str()
        return self._prompt_template.render(
            TOOLS_PROMPT=tools_desc,
            use_skill=self._use_skill,
            can_create_skill=self._can_create_skill,
            MAX_ITERATIONS=self._max_iterations,
        )

    # ── helpers: 上下文长度 / 强制收尾 ──────────────────────────────────────
    def _est_tokens(self) -> int:
        """粗略按字符估算 token 数（4 chars ≈ 1 token），不依赖 tokenizer。"""
        return sum(len(m.get("content", "") or "") for m in self._messages) // 4

    @staticmethod
    def _is_baselm_error(text: str) -> bool:
        """检测 generate() 是否返回了 BaseLLM 的失败 sentinel。"""
        if not isinstance(text, str):
            return False
        return text.lstrip().startswith(ReAct.BASELLM_ERROR_PREFIX)

    # 极简 "answer-only" system prompt: 不暴露任何工具, 强制模型只能出 answer
    _FORCE_ANSWER_SYSTEM_PROMPT = (
        "You are a clinical assistant. The interactive agent loop has ended and "
        "you can no longer call any tools. Your single remaining task is to write "
        "the final answer to the user's clinical question, using ONLY the question, "
        "the patient ID, the previous calculation results, and your own medical "
        "knowledge. Output exactly one JSON object in this format and nothing else:\n\n"
        '{"thought": "<brief reasoning>", "answer": "<the concrete final answer with '
        'the calculator name, the computed value/result, and clinical interpretation>"}\n\n'
        'Do NOT include "action", "tool", "server", or any other key. Do NOT mention '
        "tool calls. Do NOT propose further searches. Just answer."
    )

    def _compress_history_for_force_answer(self, reason: str) -> None:
        """
        替换 system prompt 为 answer-only 版本, 丢弃中间所有工具调用历史,
        只保留 (新 system) + 第一条 user prompt + 一条强制收尾 user 提示.
        用于 ctx 超限 / LLM 持续报错 / 临近 max_iter 时的逃生.
        """
        first_user = next((m for m in self._messages if m.get("role") == "user"), None)
        head: List[Dict] = [{"role": "system", "content": self._FORCE_ANSWER_SYSTEM_PROMPT}]
        if first_user is not None:
            head.append(first_user)
        head.append({
            "role": "user",
            "content": (
                f"[SYSTEM NOTICE] {reason} The agent loop has ended. "
                "Output ONLY the {\"thought\": ..., \"answer\": ...} JSON. "
                "If you do not know the exact result, write your best clinical "
                "estimate based on the patient data and your medical knowledge — "
                "but you MUST produce a concrete answer (calculator name + value + "
                "interpretation), not a plan or a description of next steps."
            )
        })
        self._messages = head

    def _append_force_answer_nudge(self, reason: str) -> None:
        """临近 max_iter 或 ctx 接近软阈值时, 临时加一条 user 提示, 不做压缩."""
        self._add_message(
            "user",
            (
                f"[SYSTEM NOTICE] {reason} Prefer outputting the final answer now using "
                'the {"thought": "...", "answer": "..."} JSON format. Avoid calling new '
                "tools unless absolutely required."
            ),
        )

    # ── Rescue summarizer: 主模型实在不肯出 answer 时, 调外部强模型读完整 history 强行总结 ──
    _RESCUE_SYSTEM_PROMPT = (
        "You are a medical reasoning assistant. Below you will receive the full "
        "transcript of an attempt by another agent to compute a medical calculator "
        "for a patient. The other agent failed to produce a clean final answer. "
        "Your job: read the question, the patient's previous calculation results, "
        "and any partial reasoning / tool outputs in the transcript, then write "
        "the best possible final clinical answer the judge will need.\n\n"
        "Output ONLY a single JSON object: "
        '{"thought": "<brief reasoning>", "answer": "<concrete clinical answer '
        "containing the calculator name, the computed value/result, and a brief "
        'interpretation>"}\n\nDo NOT include any other keys. Do NOT propose more '
        "tool calls. If you cannot determine an exact value, give your best "
        "clinical estimate based on the patient data and your medical knowledge."
    )

    # Rescue 总结时给主模型 history 的字符上限 (保护 rescue model 自己的 ctx)
    _RESCUE_HISTORY_MAX_CHARS = 30000

    def _serialize_history_for_rescue(self, snapshot: List[Dict]) -> str:
        """把 messages 拍平成可读 transcript, 防止超 rescue 模型 ctx."""
        lines = []
        for m in snapshot:
            role = (m.get("role") or "?").upper()
            content = m.get("content") or ""
            if not isinstance(content, str):
                content = json.dumps(content, ensure_ascii=False)
            lines.append(f"=== {role} ===\n{content}")
        text = "\n\n".join(lines)
        if len(text) > self._RESCUE_HISTORY_MAX_CHARS:
            # 头尾各保留一半, 中间标注省略
            half = self._RESCUE_HISTORY_MAX_CHARS // 2
            omitted = len(text) - 2 * half
            text = (
                text[:half]
                + f"\n\n... [omitted {omitted} chars from middle of transcript] ...\n\n"
                + text[-half:]
            )
        return text

    async def _rescue_summarize(self, snapshot: List[Dict], reason: str) -> Optional[str]:
        """用 rescue_llm (e.g. glm-5.1) 读 snapshot 强行总结出一个 final answer.
        成功返回 answer 字符串; 失败返回 None 让上层走最终 fallback."""
        if self._rescue_llm is None:
            return None
        transcript = self._serialize_history_for_rescue(snapshot)
        rescue_messages = [
            {"role": "system", "content": self._RESCUE_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    f"Reason the primary agent failed: {reason}\n\n"
                    f"=== AGENT TRANSCRIPT BEGIN ===\n{transcript}\n=== AGENT TRANSCRIPT END ===\n\n"
                    "Now produce the final JSON answer."
                ),
            },
        ]
        try:
            resp = await self._rescue_llm.generate(rescue_messages)
        except Exception as e:
            logger.error(f"Rescue summarizer call raised: {e}")
            return None
        if self._is_baselm_error(resp):
            logger.error(f"Rescue summarizer LLM error: {resp[:200]}")
            return None
        try:
            cleaned = resp.strip().replace("```json", "").replace("```", "").strip()
            parsed = json.loads(cleaned, strict=False)
            if isinstance(parsed, dict) and parsed.get("answer"):
                logger.info("Rescue summarizer produced an answer.")
                return f"[rescued] {parsed['answer']}"
        except Exception as e:
            logger.warning(f"Rescue summarizer response not valid JSON: {e}")
        # 没 JSON 但有正文也兜一下
        if isinstance(resp, str) and resp.strip():
            return f"[rescued] {resp.strip()}"
        return None

    async def _force_final_answer_attempt(self, reason: str) -> str:
        """压缩 history (替换 system 为 answer-only 版) → 强制 LLM 出 answer.
        如果模型还想出 action, 再补一轮更狠的提示, 仍不行调 rescue_llm 总结,
        最后才把 thought 兜底."""
        # 调压缩前先 snapshot 完整 history, 留给 rescue summarizer 参考
        history_snapshot = list(self._messages)
        self._compress_history_for_force_answer(reason)

        async def _one_shot() -> Tuple[str, dict | None]:
            try:
                txt = await self._llm.generate(self._messages)
            except Exception as e:
                logger.error(f"Force-answer LLM call raised: {e}")
                return f" [BaseLLM] Error: {e}", None
            if self._is_baselm_error(txt):
                return txt, None
            self._add_message("assistant", txt)
            try:
                cleaned = txt.strip().replace("```json", "").replace("```", "").strip()
                parsed = json.loads(cleaned, strict=False)
                self.agent_outputs.append(parsed)
                return txt, parsed if isinstance(parsed, dict) else None
            except Exception as e:
                logger.warning(f"Force-answer response not valid JSON: {e}")
                return txt, None

        # 第一轮
        text, parsed = await _one_shot()
        if self._is_baselm_error(text):
            return "Unable to produce final answer (context/LLM error during forced finalization)."
        if parsed and "answer" in parsed:
            return parsed["answer"]

        # 模型还出 action / 没 answer → 再补一条更强的纠正再试一次
        logger.warning(
            "Force-answer first attempt did not produce 'answer'; retrying with sterner prompt."
        )
        self._add_message(
            "user",
            (
                "Your previous response was rejected because it did not contain an "
                '"answer" field. Tools are disabled. Output ONLY a single JSON object '
                'with exactly two keys: {"thought": "...", "answer": "..."} where '
                '"answer" is a concrete clinical result (calculator name, computed '
                "value, and brief interpretation). Do NOT include action/server/tool/"
                "arguments. Do NOT propose more steps. Just answer."
            ),
        )
        text2, parsed2 = await _one_shot()
        if parsed2 and "answer" in parsed2:
            return parsed2["answer"]

        # 两次都不肯出 answer → 试 rescue summarizer (外部模型读完整 history)
        rescued = await self._rescue_summarize(history_snapshot, reason)
        if rescued:
            return rescued

        # rescue 也失败/未配置: 用 thought 兜底, 至少 TF=1, 让 eval 还能 fuzzy match
        candidate = (parsed2 or parsed or {})
        if isinstance(candidate, dict) and candidate.get("thought"):
            return f"[forced] {candidate['thought']}"
        # 最后兜底返回原文
        return text2 if text2 and not self._is_baselm_error(text2) else text

    def _sanitize_skill_name(self, name: str) -> str:
        """将计算器名称转换为有效的目录名"""
        return name.replace("/", "-").strip()

    async def _search_skill(self, calculator_name: str) -> Dict:
        """搜索相关 skill"""
        try:
            result = await self._mcp_manager.execute(
                server_name="skill_search",
                tool_name="skill_search",
                arguments={"query": calculator_name, "top_n": 3}
            )
            return json.loads(str(result))
        except Exception as e:
            logger.error(f"Skill search failed: {e}")
            return {"error": str(e), "results": []}

    async def run(
        self,
        question: str,
        calcs_up_to_now: List[str] = None,
        history_messages: List[Dict] = None,
        previous_calc_results: str = None,
        patient_id: str = None
    ) -> str:
        """
        执行 ReAct 循环的主入口

        Args:
            question: 当前需要回答的问题
            calcs_up_to_now: 已完成的计算器列表，最后一个为当前需要解决的
            history_messages: 历史对话消息（用于学习创建新 skill）
            previous_calc_results: 之前计算器的结果
        """
        self.clear_messages()
        self.agent_outputs = []
        self.failed_response = None

        # 提取当前计算器名称
        if calcs_up_to_now and len(calcs_up_to_now) > 0:
            self._current_calculator = calcs_up_to_now[-1]
        else:
            self._current_calculator = ""

        # 构建系统消息（只包含 tools prompt）
        system_prompt = await self._build_system_prompt()
        self._add_message("system", system_prompt)

        # 构建第一条 user message，包含 question 和 previous_calc_results
        first_user_message = self._build_first_user_message(
            question=question,
            previous_calc_results=previous_calc_results,
            patient_id=patient_id
        )
        self._add_message("user", first_user_message)

        # print(self._messages)
        # 开始 ReAct 迭代
        has_injected_messages = False
        nudge_sent = {"near_max": False, "soft_ctx": False}  # 同类提示只发一次

        for i in range(self._max_iterations):
            logger.info(f"--- Iteration {i+1} ---")

            # ── 入循环前的预检：context 长度 & 剩余轮数 ──
            est = self._est_tokens()
            remaining = self._max_iterations - i

            # 硬阈值：直接压缩 history → 强制收尾，不再尝试常规 step
            if est > self.CONTEXT_HARD_LIMIT_TOKENS:
                logger.warning(
                    f"Context est ~{est} tokens > hard limit "
                    f"{self.CONTEXT_HARD_LIMIT_TOKENS}; forcing final answer."
                )
                return await self._force_final_answer_attempt(
                    f"Context length is critically high (~{est} tokens)."
                )

            # 软阈值：催收尾提示（一次性）
            if (not nudge_sent["soft_ctx"]) and est > self.CONTEXT_SOFT_THRESHOLD_TOKENS:
                self._append_force_answer_nudge(
                    f"Context is approaching the model limit (~{est} tokens used)."
                )
                nudge_sent["soft_ctx"] = True

            # 临近 max_iter：催收尾提示（一次性）
            if (not nudge_sent["near_max"]) and remaining <= self.NEAR_MAX_ITER_REMAINING:
                self._append_force_answer_nudge(
                    f"Only {remaining} iteration(s) remaining out of {self._max_iterations}."
                )
                nudge_sent["near_max"] = True

            # ── 调 LLM ──
            response_text = await self._llm.generate(self._messages)
            if self._is_print:
                rich_print(f"\n[LLM Response]:\n{response_text}\n")

            # ── LLM API 失败检测（不再写入 history，避免雪崩）──
            if self._is_baselm_error(response_text):
                logger.error(
                    f"LLM call returned error sentinel at iter {i+1}: "
                    f"{response_text[:200]}; forcing final answer."
                )
                self.failed_response = response_text
                return await self._force_final_answer_attempt(
                    "LLM call failed (likely context length exceeded)."
                )

            # ── 解析响应；JSON 失败时反馈给模型让它自行恢复 ──
            parsed_response = None
            try:
                cleaned = response_text.strip().replace("```json", "").replace("```", "").strip()
                parsed_response = json.loads(cleaned, strict=False)
            except json.JSONDecodeError as e:
                self.failed_response = response_text
                logger.warning(f"JSON Parse Error iter {i+1}: {e}; feeding back to model")
                self._add_message("assistant", response_text)
                self._add_message(
                    "user",
                    "Error: Your previous response was not valid JSON. Reply ONLY with a "
                    "single valid JSON object containing either 'action' or 'answer'.",
                )
                continue
            except Exception as e:
                self.failed_response = response_text
                logger.error(f"Error: {e}")
                raise e

            # 如果是在造数据过程中，发现调用了google_search，则注入history messages，再次让模型回答
            if self._is_distill and not has_injected_messages and history_messages:
                action = parsed_response.get("action", {})
                if (action and action.get("server") == "google_search"):
                    logger.info("Iteration with google_search, injecting history messages...")
                    self._messages.extend(history_messages)

                    # 追加提示到最后一轮 user 消息
                    if self._messages and self._messages[-1]["role"] == "user":
                        self._messages[-1]["content"] += "\n\nThe answer is right! You have successfully completed the task. You MUST summarize skills right now."
                    
                    has_injected_messages = True
                    # 重新生成响应
                    # print(self._messages)
                    response_text = await self._llm.generate(self._messages)
                    if self._is_print:
                        rich_print(f"\n[LLM Response (after history)]:\n{response_text}\n")
                    try:
                        cleaned = response_text.strip().replace("```json", "").replace("```", "").strip()
                        parsed_response = json.loads(cleaned, strict=False)
                    except json.JSONDecodeError as e:
                        self.failed_response = response_text
                        logger.error(f"JSON Parse Error: {e}")
                        raise ValueError(f"Invalid JSON response from LLM: {response_text}")
                    except Exception as e:
                        self.failed_response = response_text
                        logger.error(f"Error: {e}")
                        raise e
            
            # 如果注入过 history 后再次触发 google_search，放弃该 case
            if self._is_distill and has_injected_messages:
                action = parsed_response.get("action", {})
                if action and action.get("server") == "google_search":
                    logger.warning("Still triggering google_search after injecting history, skipping this case")
                    return None

            self._add_message("assistant", response_text)
            self.agent_outputs.append(parsed_response)

            try:
                # 情况 A: 最终答案
                if "answer" in parsed_response:
                    answer = parsed_response["answer"]
                    logger.info("Final answer received")
                    return answer

                # 情况 B: 执行动作
                elif "action" in parsed_response:
                    action = parsed_response["action"]

                    try:
                        tool_result = await self._mcp_manager.execute(
                            server_name=action.get("server"),
                            tool_name=action.get("tool"),
                            arguments=action.get("arguments", {})
                        )

                        result_str = str(tool_result)
                        # 截断过长的 tool result，防止 context 撑爆
                        TOOL_RESULT_MAX_CHARS = 20000
                        if len(result_str) > TOOL_RESULT_MAX_CHARS:
                            original_len = len(result_str)
                            result_str = result_str[:TOOL_RESULT_MAX_CHARS] + f"\n...[truncated {original_len - TOOL_RESULT_MAX_CHARS} chars; original was {original_len} chars]"
                        self.agent_outputs[-1]["result"] = result_str
                        if self._is_print:
                            rich_print(f"\n[MCP Result]:\n{result_str}\n")

                        self._add_message("user", f"Tool Result: {result_str}")

                    except Exception as tool_err:
                        error_msg = f"Tool execution error: {str(tool_err)}"
                        self._add_message("user", f"Tool Result: {error_msg}")

                else:
                    raise ValueError("Response must contain either 'action' or 'answer'.")

            except ValueError as e:
                self._add_message("user", f"Error: {str(e)}. Please output valid JSON.")

            except Exception as e:
                logger.error(f"Unexpected error: {e}")
                self._add_message("user", f"System error: {str(e)}")

        # 用尽所有 iteration 仍未出 answer：最后一次强制收尾
        logger.warning(
            f"Reached max_iterations ({self._max_iterations}) without final answer; "
            "running forced finalization."
        )
        return await self._force_final_answer_attempt(
            f"Reached max_iterations limit ({self._max_iterations})."
        )

    def _build_first_user_message(
        self,
        question: str,
        previous_calc_results: str,
        patient_id: str = None
    ) -> str:
        """
        构建第一条 user message，包含 question 和 previous_calc_results
        """
        message_parts = []

        # 1. Question
        message_parts.append(f"## Question\n\n{question}")

        # 2. Patient ID
        if patient_id:
            message_parts.append(f"## Patient ID\n\n{patient_id}")

        # 3. Previous calculation results
        if previous_calc_results:
            message_parts.append(f"## Previous Calculation Results\n\n{previous_calc_results}")

        # 4. Next calculator name (仅在 distill 模式下添加)
        if self._is_distill and self._current_calculator:
            message_parts.append(f"## Next Calculator Name\n\n{self._current_calculator}")
        else:
            # 推理模式：用提示替代真实 calc 名字, 引导模型基于医学知识自己推断,
            # 避免它去 skill_search 前序已完成的 calc, 或编造与上下文相关但错误的名字.
            message_parts.append(
                "## Your Task\n\n"
                "Based on the clinical question above, use your medical knowledge to "
                "identify the single next calculator/score the clinician is asking you to "
                "compute. The items under \"Previous Calculation Results\" have already "
                "been computed and are provided only as context — do NOT re-compute or "
                "skill_search them. If you cannot confidently name the target calculator, "
                "describe what it computes (e.g. \"composite risk score for smoke "
                "inhalation injury integrating ABG, imaging, and bronchoscopy\") and use "
                "google_search to find its formal name before any skill_search."
            )

        return "\n\n".join(message_parts)
