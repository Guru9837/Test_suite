# Mutation-Guided Test Suite Generator

A multi-agent system that creates pytest tests for a Python function, executes them, runs mutation testing, classifies surviving mutants, and routes back for targeted revisions. The project uses LangGraph for stateful routing and the OpenAI Responses API for agent decisions.

> **Important:** subprocess timeouts and environment-variable filtering are defense-in-depth, not a complete sandbox. Do not expose this prototype to arbitrary untrusted code until P4 adds and validates isolated Docker execution (restricted capabilities, no network, resource limits, read-only filesystem, and no secrets in the runner environment).

## Quick start

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # Windows PowerShell: Copy-Item .env.example .env
# Add OPENAI_API_KEY to .env; keep .env out of Git.
python run.py --file examples/sample_function.py --function clamp
```

The first run appends genuine agent events to `trace.jsonl`. Do not edit or fabricate this trace. It is append-only across runs, and each record contains a `run_id` to separate runs.

Run the API locally:

```bash
uvicorn api.main:app --reload
```

Open `http://127.0.0.1:8000/docs` and submit a `POST /generate` request, for example:

```json
{
  "source_code": "def clamp(value, lower, upper):\n    if lower > upper:\n        raise ValueError('lower must not exceed upper')\n    if value < lower:\n        return lower\n    if value > upper:\n        return upper\n    return value",
  "function_name": "clamp",
  "request_notes": "Clamp to the inclusive interval; reject lower > upper.",
  "max_rounds": 3
}
```

Without `OPENAI_API_KEY`, limited deterministic fallbacks are used for local smoke tests. They are deliberately identified as fallbacks in the trace/report and are **not** evidence of full agentic behavior. Semantic test generation and supervisor choices require the API key.

## Web frontend (paste code or upload `.py`)

The `frontend/` directory contains a dependency-free HTML/CSS/JavaScript interface. It supports both pasting code and uploading a `.py` file; uploaded source is loaded into the editor so it can be reviewed or modified before submission. The page calls the existing `POST /generate` endpoint and displays the generated tests, pytest output, mutation results, and agent report.

1. Install backend dependencies and configure `OPENAI_API_KEY` in `.env` as described above.
2. Start the API from the project root: `uvicorn api.main:app --reload`.
3. Serve the frontend directory on port 5500. For example, with VS Code, open `frontend/index.html` using the Live Server extension. Alternatively, from the project root run `python -m http.server 5500 --directory frontend`.
4. Open `http://127.0.0.1:5500`, keep the backend URL at `http://127.0.0.1:8000`, and use **Backend connection → Check** to verify connectivity.

The API allows local origins on ports 5500 and 3000 by default. When hosting the frontend elsewhere, set `FRONTEND_ORIGINS` to a comma-separated allowlist of exact frontend origins, for example `https://your-frontend.example.com`. Set the backend base URL in the page to your deployed API URL.

**Deployment safety:** the current execution runner is not a security sandbox. Do not make this API public for arbitrary users until submitted code is executed in a validated isolated environment with no secrets, restricted/no network, resource limits, and a read-only filesystem. CORS is a browser policy, not a security boundary.

## Architecture

```mermaid
flowchart TD
    S[Supervisor: LLM chooses next action] --> A[Code Analyst + AST tool]
    S --> E[Adversary: edge-case selection]
    S --> W[Test Writer: generate, execute, self-repair]
    S --> C[Test Critic: accept or request revisions]
    S --> M[Mutation runner: mutmut, then explicit fallback if needed]
    S --> MA[Mutation Analyst: gap / equivalent / uncertain]
    S --> R[Reporter]
    A --> S
    E --> S
    W --> S
    C --> S
    M --> S
    MA --> S
    MA -->|genuine gap| E
    E -->|targeted case| W
```

The Supervisor is the only router. Agent nodes return state updates and append real trace events. Legal actions are constrained by the current state, but the LLM chooses among the allowed actions when configured. The local no-key path uses an explicitly logged fallback choice.

## Agent responsibilities

| Agent | File | Responsibility |
|---|---|---|
| Supervisor | `agents/supervisor.py` | Selects the next legal action, explains decisions, replans after failures, and decides when to stop. |
| Code Analyst | `agents/code_analyst.py` | Uses `ast_parser.py`, estimates complexity, and identifies branches, parameters, and risks. |
| Adversary | `agents/adversary.py` | Chooses edge cases and targets gaps highlighted by the Mutation Analyst. |
| Test Writer | `agents/test_writer.py` | Generates tests, runs them, and self-repairs failed generated modules. |
| Test Critic | `agents/test_critic.py` | Challenges weak assertions and requests specific revisions. |
| Mutation Analyst | `agents/mutation_analyst.py` | Classifies surviving mutants as likely gaps, likely equivalent, or uncertain. |
| Reporter | `agents/reporter.py` | Produces a factual run report with limitations and unresolved gaps. |

## Team ownership from the onboarding brief

- **P1 — Core Lead:** `core/*`, Supervisor, `api/main.py`, orchestration/design diagram.
- **P2 — Analysis:** Code Analyst, `tools/ast_parser.py`, Adversary, Reporter, synopsis and schemas.
- **P3 — Generation & Quality:** Test Writer, Test Critic, `tools/pytest_runner.py`, `tests/`, CI, README and agent-role documentation.
- **P4 — Execution & Deployment:** Mutation Analyst, `tools/mutmut_runner.py`, sandbox hardening, Dockerfile and deployment; capture a real deployed trace.

Use one branch per workstream (e.g. `p2/code-analyst`), small commits, and pull requests. Register each contributor's GitHub username before committing, and never commit `.env` or trace entries edited by hand.

## Running full mutmut on Windows via WSL

`mutmut` does not support native Windows. The app therefore uses its clearly labelled reduced mutation fallback when launched with native Windows Python. To run the real `mutmut` engine, run the backend inside a Linux environment such as WSL 2:

1. In an elevated PowerShell terminal, install WSL if needed: `wsl --install -d Ubuntu`, then restart if Windows requests it.
2. Open Ubuntu and navigate to the project directory under `/mnt/c/...` (or clone the repository inside the Linux filesystem).
3. Create a Linux virtual environment and install dependencies:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```

4. Configure `OPENAI_API_KEY` in the Linux environment (or a local `.env` file that is not committed) and start the API from that WSL terminal:

   ```bash
   uvicorn api.main:app --reload --host 0.0.0.0
   ```

5. Keep the frontend server running as before and use `http://127.0.0.1:8000` as the API URL. The backend's Linux Python interpreter can then invoke `mutmut` normally.

The fallback remains useful for quick local checks, but its score must always be read together with `engine`, `evaluation_scope`, `total`, `inconclusive`, and `fallback_reason`.

## Tests and CI

```bash
python -m pytest -q
```

CI checks imports, AST analysis, pytest-runner behavior, and graph routing helpers. The end-to-end LLM/mutation demo needs a configured key and the supported tools installed. The live OpenAI smoke test is opt-in: set `RUN_LIVE_OPENAI_TESTS=1` when running `python -m pytest tests/test_openai_api.py -q`.

## Known MVP limitations

1. Mutation score parsing from mutmut CLI output is best-effort because mutmut output can vary by version; raw output is preserved in the result.
2. `mutmut` does not support native Windows. On Windows the app uses a bounded `fallback_token` mutation sweep and states that the score applies only to the reduced fallback set. For full `mutmut` execution, run the project inside WSL/Linux/Docker with dependencies installed there.
3. The fallback tests operator changes, boolean literals, and selected numeric constants. Its 100% score is not equivalent to a full mutation score; check the number and categories of evaluated mutants.
4. Baseline pytest runs collect statement and branch coverage via `coverage.py`. Uncovered lines and branches are passed back to the Adversary/Test Writer loop until refinement rounds are exhausted.
5. Coverage is a guide to execution, not proof that assertions are meaningful. The heuristic offline critic is not a substitute for the LLM critic.
3. The heuristic offline critic is not a substitute for the LLM critic.
4. The temporary subprocess runner is not a security boundary. Complete isolated execution and resource/network restrictions before public deployment.
5. Deployment target (Render or Railway) remains a team decision.
