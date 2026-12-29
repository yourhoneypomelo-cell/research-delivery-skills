# P01 local development run record

## Scope

- Challenge: `ai-e194e609`
- Run tag: `local1`
- Purpose: local practice and Skill-package preparation only
- Submission: not requested and not performed
- Model/harness supplied to the driver: `gpt-6.3-astra` / `codex`
- Shell guard: every shell command used `WS_ROLE=worker`

## Inputs actually read

1. `input/task.md` (209 lines), including the output contract and the statement
   that P01 is the public development case.
2. `input/challenge.json` and `input/config.json`.
3. The public data manifest and the following downloaded text resources
   
   - `resources/common/task-instruction.txt`
   - `resources/common/output-requirements.md`
   - `resources/cases/C01/input.json`
   - `resources/cases/C02/input.json`
   - `resources/cases/C03/input.json`

The case metadata names these source files, but they were not present in the
downloaded data directory:

- `materials/C01_固定案例.docx`
- `materials/C02_固定案例.docx`
- `materials/C03_固定案例.docx`
- `materials/P01_公开开发案例.docx`

The public manifest contains only five text resources and no DOCX members. The
case metadata still records the expected SHA-256 values, so the absence is
observable and is not silently treated as an empty manuscript.

## Commands and observed results

```text
python -B .agents/skills/bohrium-play/scripts/play.py resume ai-e194e609 --run local1
  -> no existing attempts; new local run was appropriate

python -B .agents/skills/bohrium-play/scripts/play.py start ai-e194e609 \
  --run local1 --model gpt-6.3-astra --harness codex
  -> purpose=practice, route=harbor, challenge status=open

python -B .agents/skills/bohrium-play/scripts/play.py data ai-e194e609 --run local1
  -> one dataset cache with 6 files; no DOCX members

python -B .agents/skills/bohrium-play/scripts/play.py pitfalls ai-e194e609 --run local1
  -> read-only observations; no submission authority
```

## Result and limitation

`status=无法判断` for P01 because the actual Word input and its comments/highlight
locations were not available. No replacement text, score, or semantic validation
was invented. Once the DOCX is supplied, run:

```text
python scripts/read_docx.py materials/P01_公开开发案例.docx -o extraction/P01.json
python scripts/validate_result.py result/P01.json --case-id P01
```

The missing material is the only blocker recorded by this local run. The Skill
package itself is text-only and can be inspected independently.

## Local package result

The seven text members under `stage/outputs/` were archived as
`../local-answer-package.zip` for local handoff. Its final SHA-256 is recorded
in `evidence/local_package.json` outside the submission package.
A clean temporary extraction matched all seven member bytes and decoded all
members as UTF-8. `play.py audit` also passed the declared file count, size,
suffix, and UTF-8 constraints. The driver-level `prepare` command was not
completed because this practice run has no genuine `events/trace.jsonl` and the
Word inputs are absent. No trace was fabricated and no official send/upload
 was attempted.

## Repository link correction

The public repository branch for this task is
`https://github.com/yourhoneypomelo-cell/research-delivery-skills/tree/batch20-20261230-ai-e194e609`.
The package is placed in the repository's `ai-e194e609/` directory. The
reference repository README was read. Its `GitHub发布复核.csv` file was not
present on `main`, so no facts were inferred from that missing file. An empty
repository or branch is not treated as a blocker for this local package.
