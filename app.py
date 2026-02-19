import base64
import binascii
import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen

from flask import Flask, jsonify, request

app = Flask(__name__)
GITHUB_API = "https://api.github.com"
REQUEST_HEADERS = {"User-Agent": "repo-inspector"}
MAX_TEXT_FILE_SIZE = 300_000
BRANCH = "main"

import os
from openai import OpenAI

client = OpenAI(
    base_url="https://api.tokenfactory.nebius.com/v1/",
    api_key=os.environ.get("NEBIUS_API_KEY")
)

MAX_REQUESTS = 2

import re
def extract_json(text):
    match = re.search(r'```(?:json)?\s*([\s\S]*?)```', text)
    return match.group(1).strip() if match else text.strip()

def get_response(messages):
    response = client.chat.completions.create(
        model="moonshotai/Kimi-K2.5",
        messages=messages
    )
    content = response.choices[0].message.content
    print(f"[DEBUG] LLM response:\n{content}\n{'='*50}")
    return content

def summarize_with_llm(all_files, filtered_files, readme_contents, owner, repo):
    system_msg = """
        You analyze GitHub repositories and provide structured information about them.
        You'll receive: a contents of a README file, file list of .md docs, list of requirements files and a file list of other source code files. You'll also receive a file list of all files in the repository.
        You task is to write a structured summary of the project in form of a JSON object with the following fields:
        - summary: human-readable description of what the project does
        - technologies: languages, frameworks, and key libraries used
        - structure: brief description of project layout and organization.
        Example: 
        {
            "summary": "A human-readable description of what the project does and its general purpose",
            "technologies": [], # list of technologies used in the project. Start with language (Python, JavaScript, etc.) and then frameworks, libraries, etc. Ignore versions, keep only names. Keep it simple, don't add any additional details.
            "structure": "How the project is organized (main dirs, entry points), where source code files, tests, docs, etc. are located"
        }

        You can inspect specific files by providing their paths in the "need_files" field. Note that you can only inspect files from this set of files: file list of .md docs, list of requirements files and a file list of other source code files.
        To inspect specific files, respond: {"need_files": ["path1", "path2"]} (max 5, only from provided list)
        When ready, respond with given JSON schema.
    """
        
    initial_prompt = f"""
        All files in the repository: {json.dumps(all_files)}
        README contents: {json.dumps(readme_contents)}
        Docs files: {json.dumps(filtered_files['docs'])}
        Tech/requirements files: {json.dumps(filtered_files['tech'])}
        Source code files: {json.dumps(filtered_files['code'])}
        You have {MAX_REQUESTS} requests remaining.
    """
    
    messages = [{"role": "system", "content": system_msg}, {"role": "user", "content": initial_prompt}]
    
    
    for i in range(MAX_REQUESTS):
        remaining = MAX_REQUESTS - i - 1
        try:
            original_response = get_response(messages)
            resp = json.loads(extract_json(original_response))
        except Exception as e:
            if isinstance(e, json.JSONDecodeError):
                return {"status": "error", "message": f"Could not parse response as JSON. Got {original_response}"}
            else:
                return {"status": "error", "message": f"Something went wrong. Got {original_response}"}
        
        if "summary" in resp and "technologies" in resp and "structure" in resp:
            return {"summary": resp["summary"], "technologies": resp["technologies"], "structure": resp["structure"]}
        
        if "need_files" in resp:
            messages.append({"role": "assistant", "content": json.dumps(resp)})
            file_contents = {f: get_file_content(owner, repo, f) for f in resp["need_files"]}
            if remaining > 0:
                messages.append({"role": "user", "content": f"{json.dumps(file_contents)}\n\nYou have {remaining} requests remaining."})
            else:
                messages.append({"role": "user", "content": f"""{json.dumps(file_contents)}\n\nNo requests remaining. You MUST respond now with JSON object in the following schema:
                {{
                    "summary": "A human-readable description of what the project does and its general purpose",
                    "technologies": [], # list of technologies used in the project. Start with language (Python, JavaScript, etc.) and then frameworks, libraries, etc. Ignore versions, keep only names. Keep it simple, don't add any additional details.
                    "structure": "How the project is organized (main dirs, entry points), where source code files, tests, docs, etc. are located"
                }}
                """})
            
                
    try:
        final_original_response = get_response(messages)
        final_resp = json.loads(extract_json(final_original_response))
    except json.JSONDecodeError:
        return {"status": "error", "message": f"Could not parse final response as JSON. Got {final_original_response}"}
    
    return {"summary": final_resp.get("summary", "Could not generate summary"), "technologies": final_resp.get("technologies", []), "structure": final_resp.get("structure", "")}


def parse_github_url(github_url):
    parsed = urlparse(github_url.strip())
    if parsed.netloc not in {"github.com", "www.github.com"}:
        raise ValueError("github_url must point to github.com")

    parts = [part for part in parsed.path.split("/") if part]
    if len(parts) < 2:
        raise ValueError("github_url must look like https://github.com/owner/repo")

    owner = parts[0]
    repo = parts[1].removesuffix(".git")
    if not owner or not repo:
        raise ValueError("github_url must include owner and repo")

    return owner, repo


def github_get_json(url):
    req = Request(url, headers=REQUEST_HEADERS)
    try:
        with urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except HTTPError as exc:
        payload = exc.read().decode("utf-8", errors="ignore")
        message = f"GitHub API error ({exc.code})"
        try:
            message = json.loads(payload).get("message", message)
        except json.JSONDecodeError:
            pass
        raise RuntimeError(f"{exc.code}:{message}") from exc
    except URLError as exc:
        raise RuntimeError(f"503:Cannot reach GitHub: {exc.reason}") from exc


def get_repo_tree(owner, repo):
    tree_url = (
        f"{GITHUB_API}/repos/{owner}/{repo}/git/trees/{quote(BRANCH, safe='')}?recursive=1"
    )
    tree_data = github_get_json(tree_url)
    entries = tree_data.get("tree", [])
    files = sorted(item["path"] for item in entries if item.get("type") == "blob")
    return files


def get_file_content(owner, repo, file_path):
    content_url = f"{GITHUB_API}/repos/{owner}/{repo}/contents/{quote(file_path)}?ref={quote(BRANCH, safe='')}"
    content_obj = github_get_json(content_url)
    encoded = content_obj.get("content", "")
    try:
        raw_bytes = base64.b64decode(encoded, validate=False)
        return raw_bytes.decode("utf-8")
    except (binascii.Error, UnicodeDecodeError, ValueError) as exc:
        raise ValueError("Could not decode file as UTF-8 text") from exc


def runtime_error_response(exc):
    raw = str(exc)
    if ":" in raw:
        status, message = raw.split(":", 1)
        if status.isdigit():
            return int(status), message.strip()
    return 502, raw.strip()


def filter_files(files):
    src_dirs = ('src/', 'lib/', 'app/', 'pkg/', 'core/', 'docs/')
    tech_files = {'requirements.txt', 'pyproject.toml', 'setup.py', 'setup.cfg', 'pipfile'}
    code, docs, tech, readme = [], [], [], []
    for f in files:
        if '__' in f:
            continue
        lower = f.lower()
        name = lower.split('/')[-1]
        if lower.startswith(src_dirs):
            code.append(f)
        if lower.endswith('.md'):
            docs.append(f)
        if name.startswith('readme'):
            readme.append(f)
        if name in tech_files:
            tech.append(f)
    return {'code': code, 'docs': docs, 'readme': readme, 'tech': tech}


@app.post("/summarize")
def summarize():
    body = request.get_json(silent=True) or {}
    github_url = (body.get("github_url") or "").strip()
    if not github_url:
        return jsonify({"status": "error", "message": "github_url is required"}), 400

    try:
        owner, repo = parse_github_url(github_url)
        files = get_repo_tree(owner, repo)
        filtered_files = filter_files(files)
        readme_contents = {f: get_file_content(owner, repo, f) for f in filtered_files['readme']}
        result = summarize_with_llm(files, filtered_files, readme_contents, owner, repo)
        return jsonify(result)
    except ValueError as exc:
        return jsonify({"status": "error", "message": str(exc)}), 400
    except RuntimeError as exc:
        status, message = runtime_error_response(exc)
        return jsonify({"status": "error", "message": message}), status

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000)
