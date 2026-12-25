"""
An MCP server for searching similar skills using 2-gram Jaccard Similarity.

npx @modelcontextprotocol/inspector python server.py
"""
import os
import json
import logging
import click
from pathlib import Path
from typing import List, Dict, Set
from mcp.server.fastmcp import FastMCP


logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# Default skills root path
SKILLS_ROOT_PATH = os.environ.get(
    "SKILLS_ROOT_PATH",
    "${PROJ_ROOT}/main/src/skills"
)


def tokenize_2gram(text: str) -> Set[str]:
    """Convert text to lowercase and extract 2-gram tokens."""
    text = text.lower().strip()
    text = f" {text} "
    ngrams = set()
    for i in range(len(text) - 1):
        ngrams.add(text[i:i+2])
    return ngrams


def jaccard_similarity(set1: Set[str], set2: Set[str]) -> float:
    """Calculate Jaccard similarity between two sets."""
    if not set1 and not set2:
        return 1.0
    if not set1 or not set2:
        return 0.0
    intersection = len(set1 & set2)
    union = len(set1 | set2)
    return intersection / union if union > 0 else 0.0


def parse_skill_frontmatter(skill_md_path: Path) -> Dict:
    """Parse the frontmatter from a SKILL.md file."""
    try:
        with open(skill_md_path, 'r', encoding='utf-8') as f:
            content = f.read()
        if content.startswith('---'):
            parts = content.split('---', 2)
            if len(parts) >= 3:
                frontmatter_str = parts[1].strip()
                frontmatter = {}
                for line in frontmatter_str.split('\n'):
                    if ':' in line:
                        key, value = line.split(':', 1)
                        key = key.strip()
                        value = value.strip()
                        if value.startswith('>') or value == '':
                            continue
                        if value.startswith('"') and value.endswith('"'):
                            value = value[1:-1]
                        frontmatter[key] = value
                return frontmatter
        return {}
    except Exception as e:
        logger.warning(f"Failed to parse frontmatter from {skill_md_path}: {e}")
        return {}


def get_skills(skills_dir: str) -> List[Dict]:
    """Get all skills from the skills directory.

    Returns paths relative to the skills root directory.
    """
    skills_path = Path(skills_dir)
    if not skills_path.exists():
        return []

    skills = []
    for item in skills_path.iterdir():
        if item.is_dir() and not item.name.startswith('__'):
            skill_md = item / "SKILL.md"
            if skill_md.exists():
                frontmatter = parse_skill_frontmatter(skill_md)
                skill_name = frontmatter.get('name', item.name)
                description = frontmatter.get('description', '')

                # 使用相对于 skills root 的相对路径
                relative_dir = item.name  # 目录名就是相对路径
                relative_md_path = f"{relative_dir}/SKILL.md"

                scripts_dir = item / "scripts"
                code_paths = []
                if scripts_dir.exists():
                    # 收集 scripts 目录下所有 Python 文件的相对路径
                    for code_file in scripts_dir.glob("*.py"):
                        code_paths.append(f"{relative_dir}/scripts/{code_file.name}")

                skills.append({
                    "skill_name": skill_name,
                    "directory_name": item.name,
                    "path": relative_dir,
                    "skill_md_path": relative_md_path,
                    "code_paths": code_paths,
                    "description": description,
                    "has_scripts": len(code_paths) > 0
                })
    return skills


def build_server(port: int) -> FastMCP:
    """Initializes the Skill Search MCP server."""
    mcp = FastMCP("skill_search", port=port)

    @mcp.tool()
    async def skill_search(
        query: str,
        top_n: int = 3
    ) -> str:
        """
        Search for similar skills using 2-gram Jaccard Similarity.

        Args:
            query: The search query string to find similar skills.
            top_n: Number of top similar skills to return (default: 3, max: 20).

        Returns:
            JSON string containing list of similar skills with their details.

        Example:
            skill_search("calculate bmi", top_n=3)
        """
        top_n = min(max(1, top_n), 20)
        min_similarity = 0.5  # 默认阈值
        logger.info(f"Searching skills for query: '{query}' (top_n={top_n}, min_similarity={min_similarity})")

        skills = get_skills(SKILLS_ROOT_PATH)

        if not skills:
            return json.dumps({
                "error": f"No skills found in directory: {SKILLS_ROOT_PATH}"
            }, ensure_ascii=False, indent=2)

        # Calculate similarity
        query_tokens = tokenize_2gram(query)
        results = []
        for skill in skills:
            skill_tokens = tokenize_2gram(skill["skill_name"])
            similarity = jaccard_similarity(query_tokens, skill_tokens)
            if similarity >= min_similarity:
                results.append({**skill, "similarity": round(similarity, 4)})

        # Sort by similarity
        results.sort(key=lambda x: x["similarity"], reverse=True)

        return json.dumps({
            "query": query,
            "total_skills": len(skills),
            "filtered_count": len(results),
            "results": results[:top_n]
        }, ensure_ascii=False, indent=2)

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
    """Starts the Skill Search MCP server."""
    assert transport.lower() in ["stdio", "sse"], "Transport should be `stdio` or `sse`"
    logger.info("Starting the Skill Search MCP server")
    mcp = build_server(int(port))
    mcp.run(transport=transport.lower())


if __name__ == "__main__":
    main()
