# Exact bounds on missed detections from random human audits with a language-model screen: release

The code, records and results behind the paper *Exact Bounds on Missed Detections from Random Human
Audits with a Language-Model Screen* (Kamil Kaczyński and Aleksander Wiącek, ICCS 2027, submitted). The study
registered its plan before the models ran on the study's rows; the registration, its timestamp
proofs and the record of every later deviation are part of this release.

> **Warning.** Token names and symbols in the frame, the sheets and the model answers are written by
> attackers. Many carry live phishing links and instructions to claim rewards. Do not visit them,
> and do not pass them to a tool that follows links or instructions.

## What is here

| Path | Contents |
|---|---|
| `papers/llm-lure-raters/llr/` | The package: rating instrument, model runner and server pins, frame and sample handling, the registered analyses (A1 to A3, B1 to B5), the post hoc analyses (P1 to P20) |
| `papers/llm-lure-raters/scripts/` | The producer of every result file, the model runs, and `check_release.py` |
| `papers/llm-lure-raters/results/` | Every result file, each with a `.manifest.json` naming its producer, the SHA-256 of its code and of its inputs |
| `papers/llm-lure-raters/data/frame.jsonl` | The frame: every contract of the earlier study's frame with its band and stratum |
| `papers/llm-lure-raters/config/` | The models (tag, digest, default parameters) and their publication record |
| `papers/llm-lure-raters/docs/` | The registration (`PREREG.md`), its freeze record (`prereg_freeze.json`), the OpenTimestamps proofs of both, and the record of deviations and post hoc analyses (`DEVIATIONS.md`) |
| `runs/development/`, `runs/frame/`, `runs/sample/` | Every model answer: one `episodes.jsonl` and one `run.json` per model and pass |
| `runs/screening/` | Every model answer of the experiment on labelled reviews (P19): one `episodes.jsonl` per model and review, with the identifier of the record and without its title or abstract |
| `runs/seedcheck/` | The repeated requests of the seed check |
| `runs/second_round/` | The second human round: the blinded sheet, its key, the rating page as served, and the three returned sheets named by role (`P1`, `P2`: the pair; `T`: the tie-breaker, an author), with their free-text notes column emptied |
| `runs/logs/queue_confirmatory.log` | The log of the confirmatory queue (starts and stops) |
| `analysis/src/stats.py` | The shared statistics module that the registered B5 calls, the same code as the copy in the earlier release |
| `RELEASE_MANIFEST.json` | SHA-256 of every file |
| `RELEASE_EDITS.json` | Files whose text differs from the files of record (see below) |

No rater is named in this release. The tier record (`results/second_round_tiers.json`) gives each
rater's role, tier, sheet digest and hand-in time.

## What is not here

- The earlier study's public release, which supplies the published labels, the rating protocol and
  page, and the rule: Kaczyński and Wiącek, *Fabricated Provenance in Token-Transfer Events*,
  artefacts v1.0.0, DOI 10.5281/zenodo.23722352, also at
  `https://github.com/imik-wat/fabricated-provenance-rollups`. The code reads it from
  `papers/lure-broadcast/release_repo/`; the manifests give the SHA-256 of every file read from it.
- The per-chain token volume files from which `scripts/build_frame.py` rebuilt the frame; the frame
  itself is shipped and `results/frame.json` records the comparison with the published design.
- The records of the four systematic reviews of P19: SYNERGY, DOI 10.34894/HE6NAQ, and the table of
  SYNERGY+, DOI 10.34894/DDCVCV, both CC0 1.0. `config/screening_data.json` gives the path and the
  SHA-256 of every file read.
- The model weights. `config/models.json` gives each model's tag and digest as served by Ollama
  0.40.5; the runner refused any other digest.
- The manuscript, the code that formats results for it, and the tests.

## Files that differ from the files of record

Every Python file is shipped without comments and docstrings: each was parsed and written back
from its syntax tree (`ast.unparse`), keeping only the first line of a module docstring, which the
scripts print as their description. The seven code files frozen by the registration
(`llr/prompt.py`, `llr/runner.py`, `llr/backends.py`, `llr/server.py`, `llr/release.py`,
`llr/queue.py`, `scripts/queue_confirmatory.py`) are the exception: they ship byte for byte, so that
they can be checked against the freeze record and its timestamp proof. A few result notes and `DEVIATIONS.md` are worded differently,
one input path recorded in `results/g1_adequacy.manifest.json` names a rater of the earlier study by
role, and the free-text notes column of the three returned sheets is emptied, so
`results/second_round_tiers.json` gives the digests of the shipped sheets. `RELEASE_EDITS.json`
lists every such file with the SHA-256 of the file of record and of the shipped file. For code files
it also gives a digest of the syntax tree without docstrings and without the free-text `NOTE`
constant (`llr/codehash.py`), which is the same for both: the code computes the same. The manifests
record the digests of the files of record. The commit identifiers in the manifests refer to the
development repository, which is not public.

## Checking and recomputing

Python 3.11:

```sh
python3.11 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python papers/llm-lure-raters/scripts/check_release.py
```

`check_release.py` checks every file against `RELEASE_MANIFEST.json`, checks the code digests of
the edited files, and reports for each result whether its code ships as recorded.

To recompute a result, place the earlier release at `papers/lure-broadcast/release_repo/`, make the
release a git repository (the producers refuse to run unless their code equals a committed version),
move the result and its manifest aside, and run its producer with `--branch HEAD` and, where it reads
runs, `--runs-root runs`:

```sh
git init -q && git add -A && git commit -qm release
cd papers/llm-lure-raters
mkdir -p ../../previous && mv results/second_round_analysis.* ../../previous/
python scripts/analyse_second_round.py --branch HEAD --runs-root ../../runs
cmp results/second_round_analysis.json ../../previous/second_round_analysis.json
```

| Result | Producer | Notes |
|---|---|---|
| `g1_adequacy.json` | `g1_adequacy.py` | Gate G1 on the earlier study's sample |
| `second_round_planning.json` | `plan_second_round.py` | Planning figures for the second round |
| `development_report.json` | `report_development.py --runs-root` | Development pass |
| `sample_analysis.json` | `analyse_sample.py` | Registered A1 to A3 |
| `second_round_analysis.json` | `analyse_second_round.py` | Registered B1 to B5 |
| `second_round_description.json` | `describe_second_round.py` | Description of the second round, not registered |
| `design_record.json` | `describe_design.py` | Description of the design and runs |
| `posthoc_agreement.json` | `posthoc_agreement.py` | P1 |
| `posthoc_rule.json` | `posthoc_rule.py` | P2 |
| `design_simulation.json` | `simulate_design.py` | P5 |
| `posthoc_exact.json` | `posthoc_exact.py` | P6 |
| `posthoc_rounds_exact.json` | `posthoc_rounds_exact.py` | P7; the simulation part takes hours, and its timings are wall-clock seconds that do not reproduce to the digit |
| `posthoc_comparators.json` | `posthoc_comparators.py` | P8 |
| `screen_votes.json` | `describe_screen.py` | P9 |
| `posthoc_alttest.json` | `posthoc_alttest.py` | P10 |
| `registry_dates.json` | `registry_dates.py` | P11, from the registry's answers in `config/registry_manifests.json` |
| `posthoc_scaling.json` | `posthoc_scaling.py` | P12, up to four hours; its times are wall-clock seconds on the machine of the run and depend on its load, so a recomputation reproduces the bounds and the configurations that finished only where a run is far from the time limit |
| `posthoc_solver.json` | `posthoc_solver.py` | P13, up to ten hours; the note on P12 applies to its times too |
| `posthoc_design.json` | `posthoc_design.py` | P14, about 50 minutes with six processes; the simulation that the paper reports |
| `weak_votes.json` | `describe_weak_votes.py` | P15 |
| `posthoc_union.json` | `posthoc_union.py` | P16 |
| `posthoc_missed.json` | `posthoc_missed.py` | P17 |
| `posthoc_screens.json` | `posthoc_screens.py` | P18 |
| `screening.json` | `posthoc_screening.py` | P19; needs the files named in `config/screening_data.json`, placed under `runs/synergy/` |
| `posthoc_simple_audit.json` | `posthoc_simple_audit.py` | P20 |

Not recomputable from this release alone: `frame.json` (needs the volume files), `seed_check.json`
and the model runs (need the models and the pinned server), `model_publication.json`, `timestamp_blocks.json` and `config/registry_manifests.json` (read public services at the time of the run), `second_round.manifest.json`
(the sheet builder's record; its outputs are in `runs/second_round/`), and the tier record, which
was written by hand at each hand-in. P3 (the yield test with the advertisement counted once) is a
one-sided Fisher test on counts given in `DEVIATIONS.md`, computed with
`llr.second_analysis.fisher_greater`; P4 is `model_publication.json`.

## Licence

Code, documents and other files: MIT (`LICENSE`). Data (the frame, the result files and the run
records): CC BY 4.0 (`LICENSE-DATA`).
