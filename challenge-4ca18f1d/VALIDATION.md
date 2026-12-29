# Local validation report

- JSON parsing and required field checks passed for C01, C02 and C03.
- Every pending row has `status: pending` and an explicit reason.
- No collected term has been emitted without source evidence.
- UTF-8 checks passed for all staged text files.
- A clean replay of `scripts/build_terms.py` reproduced the JSON artifacts for all three cases.
- `bohrium-play audit challenge-4ca18f1d --run local-4ca18f1d` passed with 39 staged files.
- The staged directory was zipped locally and extracted into a fresh temporary directory. All staged file sizes and hashes matched the local manifest.
- No official send, upload or score lookup was performed.

The separate `prepare` command was not used as an official-style release operation because this run is practice-only and has no board/own/trace release inputs. The local ZIP is the frozen answer package for this session.

- The public branch URL is recorded in GITHUB_URL.txt. The requested GitHub publication CSV was not present in the cloned reference repository.
