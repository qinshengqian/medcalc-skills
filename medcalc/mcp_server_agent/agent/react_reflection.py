import json
import logging
from typing import Dict, List
import os

from jinja2 import Template

from mymcp.manager import MCPManager
from agent.llm import BaseLLM
from agent.reflection import Reflection


logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# Skills root path
SKILLS_ROOT_PATH = os.environ.get(
    "SKILLS_ROOT_PATH",
    "${PROJ_ROOT}/main/src/skills"
)


class ReActWithReflection:
    """
    ReAct Agent augmented with per-step Reflection - Messages 模式.
    """

    def __init__(
        self,
        mcp_manager: MCPManager,
        llm: BaseLLM,
        max_iterations: int,
        react_prompt_path: str,
        reflection_prompt_path: str,
        use_skill: bool = False,
        can_create_skill: bool = True,
    ) -> None:
        self._mcp_manager = mcp_manager
        self._llm = llm
        self._max_iterations = max_iterations
        self._use_skill = use_skill
        self._can_create_skill = can_create_skill

        with open(react_prompt_path, 'r', encoding='utf-8') as f:
            self._prompt_template = Template(f.read())

        self._reflection = Reflection(llm, reflection_prompt_path)

        # Messages tracking
        self._messages: List[Dict] = []
        self.agent_outputs: List[Dict] = []
        self.failed_response = None
        self._current_calculator: str = ""

    def _add_message(self, role: str, content: str):
        """添加消息到对话历史"""
        self._messages.append({"role": role, "content": content})

    def get_messages(self) -> List[Dict]:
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
        tools_desc = await self._mcp_manager.list_tools_str()
        return self._prompt_template.render(
            TOOLS_PROMPT=tools_desc,
            use_skill=self._use_skill,
            can_create_skill=self._can_create_skill,
        )

    async def _call_reflection(self, question: str) -> dict:
        tools_desc = await self._mcp_manager.list_tools_str()
        history_str = self.get_history()
        return await self._reflection.evaluate(question, tools_desc, history_str)

    def _sanitize_skill_name(self, name: str) -> str:
        """将计算器名称转换为有效的目录名"""
        return name.replace("/", "-").strip()

    def _build_first_user_message(
        self,
        question: str,
        previous_calc_results: str
    ) -> str:
        """构建第一条 user message"""
        message_parts = []

        # 1. Question
        message_parts.append(f"## Question\n\n{question}")

        # 2. Previous calculation results
        if previous_calc_results:
            message_parts.append(f"## Previous Calculation Results\n\n{previous_calc_results}")

        return "\n\n".join(message_parts)

    def _format_history_for_learning(self, messages: List[Dict]) -> str:
        """格式化历史消息用于学习创建新 skill"""
        formatted = "## Historical Messages for Learning\n\n"
        formatted += "The following messages show how this calculator problem was solved before. Learn from them to create a new skill.\n\n"

        for i, msg in enumerate(messages, 1):
            role = msg.get("role", "unknown")
            content = msg.get("content", "")
            if len(content) > 2000:
                content = content[:2000] + "...[truncated]"
            formatted += f"### Message {i} ({role})\n\n{content}\n\n"

        formatted += f"\n**Skill directory name**: {self._sanitize_skill_name(self._current_calculator)}"
        formatted += f"\n**Skill directory path**: {SKILLS_ROOT_PATH}/{self._sanitize_skill_name(self._current_calculator)}/"

        return formatted

    async def run(
        self,
        question: str,
        calcs_up_to_now: List[str] = None,
        history_messages: List[Dict] = None,
        previous_calc_results: str = None
    ) -> str:
        """Execute the ReAct loop with per-step reflection."""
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

        # 构建第一条 user message
        first_user_message = self._build_first_user_message(
            question=question,
            previous_calc_results=previous_calc_results
        )
        self._add_message("user", first_user_message)

        for i in range(self._max_iterations):
            logger.info(f"--- Iteration {i+1} (ReAct+Reflection) ---")

            response_text = await self._llm.generate(self._messages)
            logger.info(f"\n--- response_text ---: {response_text}\n")

            try:
                cleaned = response_text.strip().replace("```json", "").replace("```", "").strip()
                parsed_response = json.loads(cleaned)
            except json.JSONDecodeError as e:
                self.failed_response = response_text
                logger.error(f"ReActWithReflection -- JSON Parse Error: {e}, Response: {response_text}")
                raise ValueError(f"Invalid JSON response from LLM: {response_text}")
            except Exception as e:
                self.failed_response = response_text
                logger.error(f"ReActWithReflection -- Error: {e}, Response: {response_text}")
                raise e

            self._add_message("assistant", response_text)
            self.agent_outputs.append(parsed_response)

            try:
                thought = parsed_response.get("thought", "No thought provided.")
                logger.info(f"\n--- ReAct Step {i+1} ---\n")
                logger.info(f"\n--- Thought ---: {thought}\n")

                # Case A: final answer
                if "answer" in parsed_response:
                    answer = parsed_response["answer"]
                    logger.info(f"\n--- Answer ---: {answer}\n")
                    return answer

                # Case B: tool action
                elif "action" in parsed_response:
                    action = parsed_response["action"]
                    action_log = (
                        f"Using tool `{action.get('tool')}` in server "
                        f"`{action.get('server')}` with args {action.get('arguments')}"
                    )
                    logger.info(f"\n--- Action ---: {action_log}\n")

                    try:
                        tool_result = await self._mcp_manager.execute(
                            server_name=action.get("server"),
                            tool_name=action.get("tool"),
                            arguments=action.get("arguments", {})
                        )
                        result_str = str(tool_result)
                        self.agent_outputs[-1]["result"] = result_str
                        logger.info(f"\n--- Result ---: {result_str}\n")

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

            # Reflection after every action step
            logger.info(f"--- Reflection for Iteration {i+1} ---")
            reflection_result = await self._call_reflection(question)
            logger.info(f"Reflection result: {reflection_result}")

            if not reflection_result["is_correct"]:
                feedback = (
                    f"Reflection Feedback: {reflection_result['reflection']}\n"
                    f"Please revise your approach based on this feedback."
                )
                self._add_message("user", feedback)
                logger.info(f"Reflection detected issue: {reflection_result['reflection']}")
            else:
                logger.info("Reflection: reasoning is correct, continuing.")

        return "Max iterations reached without a final answer."
