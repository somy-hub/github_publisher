import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from google import genai

GITHUB_USERNAME = "somy-hub"
MODEL_ID = "gemini-3.6-flash"

IGNORE_DIRS = {
    ".git", "node_modules", "__pycache__", ".venv", "venv", "env",
    "dist", "build", ".idea", ".vscode", ".next", "target", ".gradle"
}

CODE_EXTS = {
    ".py", ".js", ".ts", ".jsx", ".tsx", ".java", ".cpp", ".c", ".h",
    ".html", ".css", ".sql", ".kt", ".xml", ".json", ".yaml", ".yml",
    ".sh", ".ps1", ".md", ".txt", ".toml", ".gradle"
}

DEFAULT_GITIGNORE = """# Secrets & Environment
.env
.env.*
*.pem
*.key
secrets.json

# Python
__pycache__/
*.py[cod]
*$py.class
venv/
.venv/
env/

# Node / Web
node_modules/
dist/
build/
.next/

# IDEs & OS
.vscode/
.idea/
.DS_Store
Thumbs.db
"""


def run_cmd(cmd: list[str], cwd: Path, check: bool = True) -> subprocess.CompletedProcess:
    result = subprocess.run(cmd, cwd=cwd, text=True, capture_output=True, shell=False)
    if check and result.returncode != 0:
        raise RuntimeError(
            f"Command failed: {' '.join(cmd)}\nSTDERR: {result.stderr.strip()}"
        )
    return result


def get_gemini_client() -> genai.Client:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is not set. Run: setx GEMINI_API_KEY \"your_key\" and restart PowerShell."
        )
    return genai.Client(api_key=api_key)


def collect_project_context(folder: Path, max_chars: int = 20000) -> str:
    tree_lines = []
    snippets = []
    total_chars = 0

    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in sorted(dirs) if d not in IGNORE_DIRS]
        rel_root = Path(root).relative_to(folder)
        for f in sorted(files):
            rel_path = rel_root / f
            tree_lines.append(str(rel_path))

            file_path = Path(root) / f
            if file_path.suffix.lower() in CODE_EXTS and total_chars < max_chars:
                try:
                    content = file_path.read_text(encoding="utf-8", errors="ignore")
                    chunk = content[:2500]
                    snippets.append(f"\n--- FILE: {rel_path} ---\n{chunk}")
                    total_chars += len(chunk)
                except Exception:
                    pass

    tree_str = "\n".join(tree_lines[:150])
    return (
        f"PROJECT FOLDER: {folder.name}\n\n"
        f"DIRECTORY TREE:\n{tree_str}\n\n"
        f"SOURCE FILE SAMPLES:\n{''.join(snippets)}"
    )


def generate_readme_and_summary(folder: Path) -> tuple[str, str, str]:
    """Returns (readme_markdown, one_line_description, tech_stack_csv)."""
    client = get_gemini_client()
    context = collect_project_context(folder)

    prompt = f"""You are a senior software engineer preparing a project for GitHub.
Analyze the folder structure and code below, then return your response in this EXACT format with these 3 XML-style tags:

<description>
A single crisp sentence (max 110 characters) describing what this project does.
</description>

<tech_stack>
Comma-separated list of the main languages/frameworks used (e.g., Python, TensorFlow, SQL).
</tech_stack>

<readme>
Complete, recruiter-ready Markdown for README.md including:
1. Project Title & concise overview
2. Key Features (bullet points)
3. Tech Stack
4. Project Structure
5. Setup & Usage instructions accurate to the files present
(Do NOT wrap the inside of <readme> in ```markdown fences.)
</readme>

{context}
"""
    response = client.models.generate_content(
        model=MODEL_ID,
        contents=prompt,
    )
    raw = response.text or ""

    desc_match = re.search(r"<description>\s*(.*?)\s*</description>", raw, re.DOTALL)
    tech_match = re.search(r"<tech_stack>\s*(.*?)\s*</tech_stack>", raw, re.DOTALL)
    readme_match = re.search(r"<readme>\s*(.*?)\s*</readme>", raw, re.DOTALL)

    description = desc_match.group(1).strip() if desc_match else f"{folder.name} project"
    tech_stack = tech_match.group(1).strip() if tech_match else "Python"
    readme_md = readme_match.group(1).strip() if readme_match else raw.strip()

    return readme_md + "\n", description, tech_stack


def ensure_git_identity(folder: Path):
    name = run_cmd(["git", "config", "user.name"], cwd=folder, check=False).stdout.strip()
    email = run_cmd(["git", "config", "user.email"], cwd=folder, check=False).stdout.strip()
    if not name:
        run_cmd(["git", "config", "--global", "user.name", "Somy Paldaya"], cwd=folder)
    if not email:
        run_cmd(
            ["git", "config", "--global", "user.email", f"{GITHUB_USERNAME}@users.noreply.github.com"],
            cwd=folder,
        )


def sync_profile_readme(repo_name: str, repo_url: str, description: str, tech_stack: str):
    """Clones somy-hub/somy-hub into a temp folder, adds/updates the project row, and pushes."""
    temp_dir = Path(tempfile.mkdtemp(prefix="gh_profile_"))
    try:
        clone_res = run_cmd(
            ["gh", "repo", "clone", f"{GITHUB_USERNAME}/{GITHUB_USERNAME}", str(temp_dir)],
            cwd=temp_dir.parent,
            check=False,
        )
        if clone_res.returncode != 0:
            print("[!] Profile repo somy-hub/somy-hub not found yet — skipping profile table sync.")
            return

        profile_readme = temp_dir / "README.md"
        if not profile_readme.exists():
            return

        content = profile_readme.read_text(encoding="utf-8")
        start_tag = "<!-- AUTO-PROJECTS-START -->"
        end_tag = "<!-- AUTO-PROJECTS-END -->"
        if start_tag not in content or end_tag not in content:
            print("[!] Auto-project markers not found in profile README — skipping profile sync.")
            return

        new_row = f"| **[{repo_name}]({repo_url})** | {description} | {tech_stack} |"
        if f"[{repo_name}](" in content:
            print("[=] Project already listed in profile README.")
            return

        updated = content.replace(end_tag, f"{new_row}\n{end_tag}")
        profile_readme.write_text(updated, encoding="utf-8")

        run_cmd(["git", "add", "README.md"], cwd=temp_dir)
        run_cmd(["git", "commit", "-m", f"Add {repo_name} to featured projects"], cwd=temp_dir)
        run_cmd(["git", "push"], cwd=temp_dir)
        print(f"[+] Updated profile README at https://github.com/{GITHUB_USERNAME}")
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def add_repo_topics(repo_name: str, tech_stack: str, folder: Path):
    """Converts tech_stack CSV into clean GitHub topic tags and adds them via gh."""
    raw_items = [t.strip().lower() for t in tech_stack.split(",") if t.strip()]
    topics = []
    for item in raw_items:
        # GitHub topics only allow lowercase letters, numbers, and hyphens (max 50 chars)
        slug = re.sub(r"[^a-z0-9]+", "-", item).strip("-")
        if slug and len(slug) <= 50 and slug not in topics:
            topics.append(slug)

    if not topics:
        return

    cmd = ["gh", "repo", "edit", f"{GITHUB_USERNAME}/{repo_name}"]
    for topic in topics[:8]:  # Keep up to 8 crisp topics
        cmd.extend(["--add-topic", topic])

    try:
        res = run_cmd(cmd, cwd=folder, check=False)
    except FileNotFoundError as exc:
        print(f"[!] Could not add topics: {exc}")
        return
    if res.returncode == 0:
        print(f"[+] Added topics: {', '.join(topics[:8])}")
    else:
        print(f"[!] Could not add topics: {res.stderr.strip()}")


def publish_project(
    folder_path: str,
    private: bool = False,
    commit_msg: str = "Update project via Gemini GitHub Agent",
    sync_profile: bool = True,
):
    folder = Path(folder_path).resolve()
    if not folder.is_dir():
        raise FileNotFoundError(f"Folder not found: {folder}")

    repo_name = re.sub(r"[^A-Za-z0-9._-]+", "-", folder.name).strip("-")
    visibility = "--private" if private else "--public"
    repo_url = f"https://github.com/{GITHUB_USERNAME}/{repo_name}"

    # 1. Ensure .gitignore exists
    gitignore_path = folder / ".gitignore"
    if not gitignore_path.exists():
        gitignore_path.write_text(DEFAULT_GITIGNORE, encoding="utf-8")
        print("[+] Created .gitignore")

    # 2. Generate README.md if missing or empty
    readme_path = folder / "README.md"
    readme_missing = not readme_path.exists() or readme_path.stat().st_size == 0

    if readme_missing:
        print("[*] Analyzing code with Gemini to generate README.md...")
        readme_md, description, tech_stack = generate_readme_and_summary(folder)
        readme_path.write_text(readme_md, encoding="utf-8")
        print("[+] Generated README.md")
    else:
        print("[=] Existing README.md found — keeping it")
        description = f"{repo_name} repository"
        tech_stack = "Software Project"

    # 3. Git init, stage & commit
    ensure_git_identity(folder)
    if not (folder / ".git").exists():
        run_cmd(["git", "init", "-b", "main"], cwd=folder)
        print("[+] Initialized Git repository on branch 'main'")

    run_cmd(["git", "add", "."], cwd=folder)
    status = run_cmd(["git", "status", "--porcelain"], cwd=folder).stdout.strip()
    if status:
        run_cmd(["git", "commit", "-m", commit_msg], cwd=folder)
        print(f"[+] Committed: {commit_msg}")
    else:
        print("[=] Working tree clean — no new file changes to commit")

    # 4. Create GitHub repo or push to existing remote
    remotes = run_cmd(["git", "remote"], cwd=folder).stdout.split()
    if "origin" not in remotes:
        print(f"[*] Creating GitHub repository '{GITHUB_USERNAME}/{repo_name}' ({visibility})...")
        run_cmd(
            [
                "gh", "repo", "create", repo_name, visibility,
                "--description", description,
                "--source=.", "--remote=origin", "--push",
            ],
            cwd=folder,
        )
        print(f"[SUCCESS] Published at: {repo_url}")
    else:
        run_cmd(["git", "branch", "-M", "main"], cwd=folder)
        run_cmd(["git", "push", "-u", "origin", "main"], cwd=folder)
        print(f"[SUCCESS] Pushed updates to: {repo_url}")

    add_repo_topics(repo_name, tech_stack, folder)

    # 5. Sync to main profile README if public
    if sync_profile and not private:
        sync_profile_readme(repo_name, repo_url, description, tech_stack)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Automatically generate README.md via Gemini and push a local folder to GitHub."
    )
    parser.add_argument("folder", help="Path to your local project folder")
    parser.add_argument("--private", action="store_true", help="Create a private repository (default: public)")
    parser.add_argument("--no-profile-sync", action="store_true", help="Skip updating somy-hub/somy-hub README")
    parser.add_argument("-m", "--message", default="Initial commit via Gemini GitHub Agent", help="Git commit message")
    args = parser.parse_args()

    try:
        publish_project(
            folder_path=args.folder,
            private=args.private,
            commit_msg=args.message,
            sync_profile=not args.no_profile_sync,
        )
    except Exception as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        sys.exit(1)
