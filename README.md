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

# Part 3: What Was Implemented

Built a Flask (Python 3.10) backend with one endpoint: `POST /summarize`. It validates `github_url`, fetches public repository data from GitHub API, and returns a generated summary, technologies list, and structure description.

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

Error handling:
- `400` invalid JSON/body/URL format or missing `github_url`
- `404` repository not found or not publicly accessible
- `502` GitHub API/unavailable upstream errors
- `500` unexpected internal server errors
