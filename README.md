# 🤝 AI Scrum Team with Semantic Kernel 🚀

This repo demonstrates how to build an **AI-first Scrum Team** using the [Microsoft Semantic Kernel](https://github.com/microsoft/semantic-kernel) **Group Chat Orchestration** pattern.

## 🆕 Microsoft Agent Framework version

`scrum_team/` is a second, newer team built on [Microsoft Agent Framework](https://learn.microsoft.com/en-us/agent-framework/overview/?pivots=programming-language-python), the successor to Semantic Kernel. It goes further than documents: it writes the feature, runs its tests and stops for your approval. The original Semantic Kernel version described below is unchanged.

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

How it works:

- **Code decides the order, agents do the thinking.** The process is a workflow graph, not a group chat. Agents hand over typed artefacts.
- **Tests come first and the developer cannot change them.** Every acceptance criterion must be linked to a test that ran and passed.
- **Tests are run, not judged by a model.** The release gate only opens when they pass and the review has no blockers.
- **Rework is limited.** After 3 failed rounds (`--max-rework`) the team asks you for help.
- **Runs can wait.** Each pause is saved, so you can approve days later or continue after a crash.

### Try it without a model

Needs Python 3.11 or newer and Docker.

```bash
pip install --require-hashes -r requirements-maf.txt
docker build -t scrum-team-sandbox sandbox
python -m scrum_team run examples/promo_code_requirement.txt --demo
```

The run stops at the scope gate and prints the command to answer it:

```bash
python -m scrum_team decide <run-id> approve
python -m scrum_team decide <run-id> revise -m "Codes must be case-insensitive"
```

See [examples/delivery_slots](examples/delivery_slots) for the output of a full run with real language models.

### Use a real model

Copy `.env.example` to `.env`, fill it in and drop `--demo`. The model must support structured outputs. `SCRUM_MODEL_<ROLE>` gives one role its own model, for example a stronger one for `REVIEWER`. `--token-budget` (default 500,000) caps a run, and is checked before each model call; after raising it, use `python -m scrum_team continue <run-id> --token-budget 800000`.

### What you get

Each run has its own folder, `output/<run-id>/`:

| Path | Content |
| --- | --- |
| `feature/src`, `feature/tests` | The code and its tests |
| `artefacts/` | Brief, backlog, design, tests, review as JSON |
| `events.jsonl` | Every agent call, test run and human decision |
| `checkpoints/` | Saved state. Contains pickled data, so never load checkpoints from someone else |

Set `OTEL_EXPORTER_OTLP_ENDPOINT` to send OpenTelemetry traces.

### Limits

- It builds new, small Python features (standard library and FastAPI). It does not edit an existing codebase or open pull requests.
- Generated code runs without network access. `--sandbox local` skips Docker, but then that code runs directly on your machine.
- Passing tests are evidence, not proof. The tests import the generated code, so deliberately hostile code could fake a pass. Read the code before you approve a release.
- Keep the version pins. `agent-framework` 1.26.1 and 1.26.2 on PyPI were [malicious](https://github.com/advisories/GHSA-764m-3ppc-5m73).

Run this project's tests with `python -m pytest tests`.

---

## 📌 Use Case

Simulate a collaborative Scrum team that turns raw requirements into production-ready Agile artifacts:
- **Product Owner Agent:** Generates System Requirements Specification (SRS).
- **Business Analyst Agent:** Breaks SRS into detailed User Stories & Acceptance Criteria.
- **Solution Architect Agent:** Designs Solution Architecture, identifies technical dependencies.
- **QA Agent:** Writes Test Scenarios and Test Cases in Gherkin syntax.

Input: ✏️ *“As a customer, I want to order groceries online for same-day delivery...”*  
Output: ✅ SRS ➜ User Stories ➜ Solution Design ➜ Test Cases.

---

## 🗂️ Repo Structure

| Folder | Purpose |
| ------ | ------- |
| `agents/` | Defines each Scrum role agent and its instructions. |
| `manager/` | Contains the `ScrumGroupChatManager` class to control conversation flow, turn-taking, and termination. |
| `runtime/` | Orchestrates the agents with Semantic Kernel GroupChatOrchestration. |
| `examples/` | Includes example raw requirements for testing. |
| `.env.example` | Sample for environment variables. |
| `requirements.txt` | Python dependencies. |

---

## ⚙️ How It Works

✅ **1.** Load raw requirements from file or input.  
✅ **2.** Pass to the group chat orchestration.  
✅ **3.** Agents collaborate:  
   1️⃣ PO ➜ 2️⃣ BA ➜ 3️⃣ SA ➜ 4️⃣ QA  
✅ **4.** The manager coordinates turns & stops when the final deliverables are ready.  
✅ **5.** Final results are printed and saved.

---

## 🏃‍♂️ Quick Start

1. **Clone the repo**
   ```bash
   git clone https://github.com/your-org/ai-scrum-team-sk.git
   cd ai-scrum-team-sk
