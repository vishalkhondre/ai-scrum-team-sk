# Final review · Build an AI Scrum Team, Test-First

The six-chapter course passed a clean replay on GitHub-hosted Linux. The returning learner and critical reviewer were separate agents. The learner followed the rendered instructions in one clone of project revision `68e23045a24904dd4e96a7d11312eb9561120c14` and one Python 3.12 environment. The agents in the grocery project used scripted replies. The generated endpoint and its tests ran in Docker with networking disabled and no model key.

| Chapter | What the learner or reviewer verified |
| --- | --- |
| 1 · Scope preview | Only the Product Owner and Business Analyst completed work. The saved run held a brief, four acceptance criteria and a pending scope decision. Continuing displayed the same decision. |
| 2 · Shared contract | The starter passed the wrong input. The amended brief reached the analyst after the fix, all four handoff tests passed, and the recovered files matched the learner’s files. |
| 3 · Human scope | Revision returned work to both planning roles, an empty revision was rejected, and stopping ended the exercise run. Approval reached the architect in the separate approval test. |
| 4 · QA | Removing AC-3 and then adding only its link produced the two expected failures. Writing its test completed the four links. The full workflow rejected an incomplete QA suite before development. |
| 5 · Repair | The course ran the learner’s chapter 4 tests. Only FRESH5 at exactly 30.00 failed in round one. Changing `>` to `>=` made the same four tests pass. The learner’s own repair also passed in Docker. |
| 6 · Release | The learner reopened the same chapter 5 run, inspected both rounds and found only a scope approval. Explicit release approval recorded the local user name and reason. Reopening returned the finished state. In a separate run the reviewer chose stop after a green suite and verified that it stayed stopped. |

## Findings and corrections

- **Release evidence.** The old release checker compared tests and counts but could accept a feature whose source had changed after its passing Docker run. The revised checker compares the paths and bytes of the final Python files with the tested snapshot. Against a copy of the actual released exercise, it rejected a reverted comparison, a deleted file and an added module. Restoring the exact tested files passed. This checks the consistency of the local saved evidence.
- **Handoff test.** Chapter 2 compared serialized JSON strings, tying the exercise to spacing and field order. It now compares the parsed brief and reports when the analyst receives the raw requirement. The revised worked checkpoint and the code on the page agree.
- **Continuity and setup.** Chapter 2 implied chapter 3 would reuse the original scope run. It now explains that chapter 3 starts a separate practice run in the same checkout. The landing page identifies the chapters that need Docker and states the model-key requirement for the whole course.
- **Replay coverage.** Earlier per-chapter checks covered separate starts and the later chapter 4–6 progression. CI now also runs the entire sequence in one checkout and verifies that earlier practice files survive. Existing learners can keep their chapter 5 labs when fetching the revised chapter 6 checker.

[Hosted learner and critical review](https://github.com/vishalkhondre/ai-scrum-team-sk/actions/runs/51626509325/job/159574989274) · [Tested course source](https://github.com/vishalkhondre/ai-scrum-team-sk/tree/e9a7622fbd0037835e785884a173baa28800bba8/course)

## Reading and access checks

The rendered pages passed internal link and fragment checks, code-block comparisons and layout checks at 320, 390 and 1280 pixels. All nine distinct GitHub source and checkpoint URLs returned HTTP 200. Automated axe scans of the home page and six chapters reported no WCAG-tagged violations in light and dark themes at 1280 × 720 and 360 × 780. Human screen-reader use, completion time, macOS and Windows/WSL remain unverified.


After deployment, all 13 public pages and assets matched the verified build byte for byte. A fresh mobile browser session followed chapters 1–6, checked each checkpoint link, marked all six chapters complete, returned using the visible course map link and retained all six marks and the chosen theme after reload.

[Live course](https://vishalkhondre.github.io/ai-scrum-team-sk/) · [Pages deployment](https://github.com/vishalkhondre/ai-scrum-team-sk/actions/runs/51627198334)
