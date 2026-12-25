import json
import logging
from typing import List, Dict
from jinja2 import Template
from agent.llm import BaseLLM


logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


class Reflection:
    """Reflection Agent for evaluating ReAct reasoning history - Messages 模式."""

    def __init__(self, llm: BaseLLM, prompt_path: str):
        self._llm = llm
        with open(prompt_path, 'r', encoding='utf-8') as f:
            self._prompt_template = Template(f.read())

    async def evaluate(self, question: str, tools_desc: str, history: str) -> dict:
        """
        Evaluate the ReAct agent's current reasoning history.

        Returns:
            {
                "is_correct": bool,   # True if reasoning is on track
                "reflection": str     # Feedback text from the LLM
            }
        """
        try:
            system_prompt = self._prompt_template.render(
                QUESTION=question,
                TOOLS_PROMPT=tools_desc,
                HISTORY=history
            )

            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": "Please evaluate the current reasoning and provide your reflection."}
            ]

            response = await self._llm.generate(messages)

            cleaned = response.strip().replace("```json", "").replace("```", "").strip()
            parsed = json.loads(cleaned)

            reflection_text = parsed.get("reflection", "")

            # The prompt instructs the LLM to output "correct" when reasoning is fine
            is_correct = "correct" in reflection_text.lower()

            return {
                "is_correct": is_correct,
                "reflection": reflection_text
            }

        except Exception as e:
            logger.error(f"Reflection evaluation failed: {e}")
            # Fail open: don't block the main ReAct loop on reflection errors
            return {
                "is_correct": True,
                "reflection": f"Reflection error: {str(e)}"
            }
