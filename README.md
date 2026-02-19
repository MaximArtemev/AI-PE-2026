# Part 1: Setup And Run (Step By Step)

Assumption: machine is clean, Python is already installed.

1. Create a virtual environment:
```bash
python3 -m venv .venv
```
2. Activate it:
```bash
source .venv/bin/activate
```
3. Install dependencies:
```bash
pip install -r requirements.txt
```
4. Start the server:
```bash
python app.py
```
5. API is available at:
```text
http://localhost:8000
```
6. Quick test:
```bash
curl -X POST http://localhost:8000/summarize \
  -H "Content-Type: application/json" \
  -d '{"github_url":"https://github.com/psf/requests"}'
```

# Part 2

I chose the most recent and new OS model - Kimi K2.5, mostly because it is the most recent. It has enough context, fairly cheap and can handle a conversation with multiple messages.


# Part 3: What Was Implemented

Built a Flask (Python 3.10) backend with one endpoint: `POST /summarize`. It validates `github_url`, fetches public repository data from GitHub API, and returns a generated summary, technologies list, and structure description.

## TL;DR Implementation Details

**Architecture:**
- Single-file Flask app (~200 LOC), zero external HTTP libs (stdlib `urllib` only)
- LLM via Nebius API (`moonshotai/Kimi-K2.5`)

**Agentic LLM Loop:**
- Model receives: full file tree, README file contents, filtered file lists splitted across different areas (code/docs/tech)
- Model can request up to 5 files per turn via a specific json request
- Max 2 LLM requests per call (prevents runaway costs)
- On final turn, model is forced to produce structured JSON output

**File Filtering Strategy (`filter_files`):**
- Code: files under `src/`, `lib/`, `app/`, `pkg/`, `core/`, `docs/`
- Tech: `requirements.txt`, `pyproject.toml`, `setup.py`, `setup.cfg`, `pipfile`
- Docs: all `*.md` files
- Skips paths containing `__` (e.g., `__pycache__`)

**Design Choices:**
- Instead of passing all files from start we only pass file list to save on context
- We allow the model to request multiple files for reading. 
- We assume that due to limited number of requests the model will be able to pick the right files to read itself


Input schema:
```json
{
  "github_url": "string (required, public GitHub repo URL)"
}
```

Success output schema:
```json
{
  "summary": "string",
  "technologies": ["string"],
  "structure": "string"
}
```

Error output schema:
```json
{
  "status": "error",
  "message": "string"
}
```