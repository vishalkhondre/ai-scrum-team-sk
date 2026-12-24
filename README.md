# 🤝 AI Scrum Team

A team of AI agents that takes a written requirement and builds a small, tested Python feature. You approve the scope at the start and the release at the end. It runs on [Microsoft Agent Framework](https://learn.microsoft.com/en-us/agent-framework/overview/?pivots=programming-language-python).

```mermaid
flowchart LR
    R([Requirement]) --> PO[Product Owner] --> BA[Business Analyst] --> G1{{You approve scope}}
    G1 --> SA[Solution Architect] --> QA[QA writes tests] --> DEV[Developer] --> T[[Run tests in Docker]]
    T -- fail --> DEV
    T -- pass --> REV[Code Reviewer]
    REV -- blocker --> DEV
    REV -- ok --> G2{{You approve release}} --> F([Tested feature])
    G1 -. revise .-> PO
    G2 -. revise .-> DEV
    G2 -. fix-tests .-> QA
```

## 👥 The Team

| Role | Produces |
| --- | --- |
| **Product Owner** | Feature brief with scope, assumptions and open questions |
| **Business Analyst** | User stories with numbered acceptance criteria |
| **Solution Architect** | Modules, interfaces, design decisions and risks |
| **QA** | Tests, written before any code exists |
| **Developer** | The code |
| **Code Reviewer** | Findings; blockers go back to the developer |

See [examples/delivery_slots](examples/delivery_slots) for the output of a full run with real language models.

## 🏃 Quick Start

You need Python 3.11 or later and Docker.

1. **Clone and install**

   ```bash
   git clone https://github.com/vishalkhondre/ai-scrum-team-sk.git
   cd ai-scrum-team-sk
   pip install --require-hashes -r requirements-maf.txt
   docker build -t scrum-team-sandbox sandbox
   ```

2. **Start a run.** `--demo` uses scripted agents, so it needs no model or key.

   ```bash
   python -m scrum_team run examples/promo_code_requirement.txt --demo
   ```

3. **Answer when it stops.** The run prints its ID and the choices it accepts.

   ```bash
   python -m scrum_team decide <run-id> approve
   ```

   To ask for changes instead:

   ```bash
   python -m scrum_team decide <run-id> revise -m "Codes must be case-insensitive"
   ```

## 🔑 Use a Real Model

Copy `.env.example` to `.env`, fill it in and drop `--demo`. The model must support structured outputs. `SCRUM_MODEL_<ROLE>` gives one role its own model, for example a stronger one for `REVIEWER`. `--token-budget` (default 500,000) caps a run, and is checked before each model call; after raising it, use `python -m scrum_team continue <run-id> --token-budget 800000`.

## ⚙️ How It Works

- **Code decides the order, agents do the thinking.** The process is a workflow graph, not a group chat. Agents hand over typed artefacts.
- **Tests come first and the developer cannot change them.** Every acceptance criterion must be linked to a test that ran and passed.
- **Tests are run, not judged by a model.** The release gate only opens when they pass and the review has no blockers.
- **Rework is limited.** After 3 failed rounds (`--max-rework`) the team asks you for help.
- **Runs can wait.** Each pause is saved, so you can approve days later or continue after a crash.

## 📦 What You Get

Each run has its own folder, `output/<run-id>/`:

| Path | Content |
| --- | --- |
| `feature/src`, `feature/tests` | The code and its tests |
| `artefacts/` | Brief, backlog, design, tests, review as JSON |
| `events.jsonl` | Every agent call, test run and human decision |
| `checkpoints/` | Saved state. Contains pickled data, so never load checkpoints from someone else |

Set `OTEL_EXPORTER_OTLP_ENDPOINT` to send OpenTelemetry traces.

## ⚠️ Limits

- It builds small Python features from scratch (standard library and FastAPI). It does not edit an existing codebase or open pull requests.
- Generated code runs without network access. `--sandbox local` skips Docker, but then that code runs directly on your machine.
- Passing tests are evidence, not proof. The tests import the generated code, so deliberately hostile code could fake a pass. Read the code before you approve a release.
- Keep the version pins. `agent-framework` 1.26.1 and 1.26.2 on PyPI were [malicious](https://github.com/advisories/GHSA-764m-3ppc-5m73).

## 🗂️ Repo Structure

| Path | Purpose |
| --- | --- |
| `scrum_team/` | The agent team: roles, workflow, checks, sandbox and command line |
| `sandbox/` | Docker image the generated tests run in |
| `examples/` | Example requirements and one complete run |
| `tests/` | Tests for this project. Run them with `python -m pytest tests` |
| `requirements-maf.txt` | Locked dependencies for `scrum_team/` |
| `agents/`, `manager/`, `runtime/` | The Semantic Kernel version, described below |
| `requirements.txt` | Dependencies for the Semantic Kernel version |

## 📜 Semantic Kernel Version

The project started in 2025 as a demo of [Semantic Kernel](https://github.com/microsoft/semantic-kernel) group chat orchestration, and that code is still here. Four agents (Product Owner, Business Analyst, Solution Architect and QA) take turns writing documents: requirements, user stories, solution design and test cases. It does not write or run code.

Install it in its own virtual environment, set the first three values in `.env`, then run:

```bash
pip install -r requirements.txt httpx
python -m runtime.run_scrum_team
```

The requirement is set in `runtime/run_scrum_team.py`, and the result is saved to `scrum_output.md`.

## License

[MIT](LICENSE)
