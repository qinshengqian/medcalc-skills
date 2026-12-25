"""
An MCP server for file management operations.

Tools: read_file, create_file, edit_file

npx @modelcontextprotocol/inspector python server.py
"""
import asyncio
import os
import json
import logging
import click
from pathlib import Path
from mcp.server.fastmcp import FastMCP


logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# Default skills root path for file operations
SKILLS_ROOT_PATH = os.environ.get(
    "SKILLS_ROOT_PATH",
    "${PROJ_ROOT}/main/src/skills"
)


def resolve_path(file_path: str, base_dir: str) -> Path:
    """Resolve a file path relative to the base directory."""
    path = Path(file_path)
    if not path.is_absolute():
        path = Path(base_dir) / path
    path = path.resolve()
    base_path = Path(base_dir).resolve()
    try:
        path.relative_to(base_path)
    except ValueError:
        raise ValueError(f"Path '{file_path}' is outside the allowed base directory")
    return path


def get_relative_path(resolved_path: Path, base_dir: str) -> str:
    """Get the relative path from the base directory."""
    base_path = Path(base_dir).resolve()
    try:
        return str(resolved_path.relative_to(base_path))
    except ValueError:
        return str(resolved_path)


def build_server(port: int) -> FastMCP:
    """Initializes the File Manager MCP server."""
    mcp = FastMCP("file_manager", port=port)

    @mcp.tool()
    async def read_file(
        file_path: str,
        start_line: int = None,
        end_line: int = None
    ) -> str:
        """
        Read the contents of a file.

        Args:
            file_path: Path to the file to read, relative to the skills root directory.
                       Do NOT include 'skills/' prefix. Use path like "skill_name/SKILL.md".
            start_line: Optional starting line number (1-indexed).
            end_line: Optional ending line number (1-indexed, inclusive).

        Returns:
            The file contents as a string with line numbers.

        Example:
            read_file("ABCD2 Score for TIA/SKILL.md")
            read_file("bmi_calculator/scripts/main.py", start_line=10, end_line=20)
        """
        try:
            resolved_path = resolve_path(file_path, SKILLS_ROOT_PATH)

            if not resolved_path.exists():
                return json.dumps({"error": f"File not found: {file_path}"}, ensure_ascii=False)

            if not resolved_path.is_file():
                return json.dumps({"error": f"Path is not a file: {file_path}"}, ensure_ascii=False)

            logger.info(f"Reading file: {resolved_path}")

            # Off-load the blocking read to a worker thread so the FastMCP
            # event loop can keep servicing other RPCs while NFS is slow.
            def _read_lines():
                with open(resolved_path, 'r', encoding='utf-8') as f:
                    return f.readlines()
            lines = await asyncio.to_thread(_read_lines)

            if start_line is not None or end_line is not None:
                start_idx = (start_line - 1) if start_line else 0
                end_idx = end_line if end_line else len(lines)
                lines = lines[start_idx:end_idx]

            result_lines = []
            start_num = start_line if start_line else 1
            for i, line in enumerate(lines):
                result_lines.append(f"{start_num + i:6d}\t{line.rstrip()}")

            return "\n".join(result_lines)

        except ValueError as e:
            return json.dumps({"error": str(e)}, ensure_ascii=False)
        except Exception as e:
            return json.dumps({"error": f"Failed to read file: {str(e)}"}, ensure_ascii=False)

    @mcp.tool()
    async def create_file(
        file_path: str,
        content: str = ""
    ) -> str:
        """
        Create a new file with the specified content.

        IMPORTANT: Before creating a file, you MUST first use read_file to check if the file already exists.
        If the file exists, consider using edit_file instead.

        If the parent directory does not exist, it will be created automatically.
        If the file already exists, it will be overwritten.

        Args:
            file_path: Path for the new file, relative to the skills root directory.
                       Do NOT include 'skills/' prefix. Use path like "skill_name/SKILL.md".
            content: The content to write to the file (default: empty string).

        Returns:
            JSON string with operation result.

        Example:
            read_file("bmi_calculator/SKILL.md")  # First check if file exists
            create_file("bmi_calculator/SKILL.md", "# BMI Calculator")
        """
        try:
            resolved_path = resolve_path(file_path, SKILLS_ROOT_PATH)

            logger.info(f"Creating file: {resolved_path}")

            # Off-load mkdir + write so a slow NFS write does not block the
            # FastMCP event loop (otherwise concurrent RPCs queue up and the
            # client's wait_for(60s) can fire, triggering an MCP cancel-scope
            # bug that closes the whole stdio session).
            def _write():
                resolved_path.parent.mkdir(parents=True, exist_ok=True)
                with open(resolved_path, 'w', encoding='utf-8') as f:
                    f.write(content)
            await asyncio.to_thread(_write)

            return json.dumps({
                "status": "success",
                "message": "File created successfully",
                "file_path": get_relative_path(resolved_path, SKILLS_ROOT_PATH)
            }, ensure_ascii=False)

        except ValueError as e:
            return json.dumps({"error": str(e)}, ensure_ascii=False)
        except Exception as e:
            return json.dumps({"error": f"Failed to create file: {str(e)}"}, ensure_ascii=False)

    @mcp.tool()
    async def edit_file(
        file_path: str,
        old_string: str,
        new_string: str,
        replace_all: bool = False
    ) -> str:
        """
        Edit a file by replacing occurrences of old_string with new_string.

        IMPORTANT: Before editing a file, you MUST first use read_file to view the current content.
        This ensures you have the correct context and exact string to replace.

        Args:
            file_path: Path to the file to edit, relative to the skills root directory.
                       Do NOT include 'skills/' prefix. Use path like "skill_name/SKILL.md".
            old_string: The text to find and replace (must match exactly).
            new_string: The text to replace with.
            replace_all: If True, replace all occurrences. Default: False (first only).

        Returns:
            JSON string with operation result.

        Example:
            read_file("bmi_calculator/SKILL.md")  # First read the file
            edit_file("bmi_calculator/SKILL.md", "old text", "new text")
        """
        try:
            resolved_path = resolve_path(file_path, SKILLS_ROOT_PATH)

            if not resolved_path.exists():
                return json.dumps({"error": f"File not found: {file_path}"}, ensure_ascii=False)

            if not resolved_path.is_file():
                return json.dumps({"error": f"Path is not a file: {file_path}"}, ensure_ascii=False)

            logger.info(f"Editing file: {resolved_path}")

            def _read():
                with open(resolved_path, 'r', encoding='utf-8') as f:
                    return f.read()
            content = await asyncio.to_thread(_read)

            count = content.count(old_string)

            if count == 0:
                return json.dumps({"error": f"String not found in file"}, ensure_ascii=False)

            if replace_all:
                new_content = content.replace(old_string, new_string)
                replacements = count
            else:
                new_content = content.replace(old_string, new_string, 1)
                replacements = 1

            def _write():
                with open(resolved_path, 'w', encoding='utf-8') as f:
                    f.write(new_content)
            await asyncio.to_thread(_write)

            return json.dumps({
                "status": "success",
                "message": f"Replaced {replacements} occurrence(s)",
                "total_occurrences": count
            }, ensure_ascii=False)

        except ValueError as e:
            return json.dumps({"error": str(e)}, ensure_ascii=False)
        except Exception as e:
            return json.dumps({"error": f"Failed to edit file: {str(e)}"}, ensure_ascii=False)

    return mcp


@click.command()
@click.option(
    "--transport",
    type=click.Choice(["stdio", "sse"]),
    default="stdio",
    help="Transport type",
)
@click.option("--port", default=8000, help="Port to listen on for SSE")
def main(transport: str, port: str):
    """Starts the File Manager MCP server."""
    assert transport.lower() in ["stdio", "sse"], "Transport should be `stdio` or `sse`"
    logger.info("Starting the File Manager MCP server")
    mcp = build_server(int(port))
    mcp.run(transport=transport.lower())


if __name__ == "__main__":
    main()
