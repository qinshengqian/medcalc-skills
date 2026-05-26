"""
An MCP server for executing bash commands via subprocess

npx @modelcontextprotocol/inspector python server.py
"""
import asyncio
import click
import logging
import os
from mcp.server.fastmcp import FastMCP


logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


DEFAULT_TIMEOUT = 300  # 5 minutes

# Skills root path for working directory
SKILLS_ROOT_PATH = os.environ.get(
    "SKILLS_ROOT_PATH",
    "${PROJ_ROOT}/main/src/skills"
)


async def execute_bash_command(command: str, timeout: int = DEFAULT_TIMEOUT, cwd: str = None) -> str:
    """
    Execute a bash command and return the output.
    """
    try:
        process = await asyncio.create_subprocess_shell(
            command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=cwd
        )

        try:
            stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            process.kill()
            return f"Error: Execution timed out (limit: {timeout}s)."

        stdout_str = stdout.decode().strip() if stdout else ""
        stderr_str = stderr.decode().strip() if stderr else ""

        output = []
        if stdout_str:
            output.append(f"Output:\n{stdout_str}")
        if stderr_str:
            output.append(f"Errors/Warnings:\n{stderr_str}")

        if not output:
            return "Command executed successfully (no output)."

        return "\n\n".join(output)

    except Exception as e:
        return f"System Error executing command: {str(e)}"


def build_server(port: int) -> FastMCP:
    """
    Initializes the Bash MCP server.

    Args:
        port: Port for SSE.

    Returns: The MCP server.
    """
    mcp = FastMCP("bash", port=port)

    @mcp.tool()
    async def bash(command: str, timeout: int = DEFAULT_TIMEOUT) -> str:
        """
        Execute a bash command and return the standard output.

        IMPORTANT: This tool ONLY supports running Python scripts for skill execution.
        The script path must follow the format: {SKILL_NAME}/scripts/main.py

        Use this tool to run Python scripts for medical calculators.

        Args:
            command: The bash command to execute. Must be a Python command.
                     Example: "python {SKILL_NAME}/scripts/main.py --patient_id <PATIENT_ID>"
            timeout: Timeout in seconds (default: 300s, max: 600s).
        """
        logger.info(f"Executing bash command: {command[:100]}...")

        # Cap timeout at 600 seconds
        timeout = min(timeout, 600)

        result = await execute_bash_command(command, timeout, cwd=SKILLS_ROOT_PATH)
        return result

    return mcp


@click.command()
@click.option(
    "--transport",
    type=click.Choice(["stdio", "sse"]),
    default="stdio",
    help="Transport type",
)
@click.option("--port", default="8000", help="Port to listen on for SSE")
def main(transport: str, port: str):
    """
    Starts the Bash MCP server.

    Args:
        port: Port for SSE.
        transport: The transport type, e.g., `stdio` or `sse`.
    """
    assert transport.lower() in ["stdio", "sse"], \
        "Transport should be `stdio` or `sse`"

    logger.info("Starting the Bash MCP server")
    mcp = build_server(int(port))
    mcp.run(transport=transport.lower())
