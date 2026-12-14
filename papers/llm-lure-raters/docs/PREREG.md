# Registration of the study

Status: frozen on 2026-12-05 at the author's instruction, after the development pass and before
any model saw a published row. The commit that adds `docs/prereg_freeze.json` makes it binding; the
record holds the SHA-256 of this file, of the frame, of the model inventory, of the code that builds
requests and writes records, of the confirmatory queue, and the digest of the instrument. The record
is timestamped with OpenTimestamps (`docs/prereg_freeze.json.ots`), and the confirmatory queue
starts only after that proof is anchored in a Bitcoin block. From now on a change is a deviation:
recorded in section 11 with its date and reason, never an edit in place. The runner refuses any
confirmatory pass whose files differ from the record.

Items marked **[DEV]** were fixed after the development pass and before the freeze, using the
development rows only.

## 1. Data

- Frame: 5,614 token contracts on five chains, `data/frame.jsonl`, equal to the design of the
  published study (`results/frame.json`).
- Sample: the 408 published rows with the answers of four raters from the public release.
- Human references, as in the published study: the *agreed* label of the registered pair (R1, R2),
  and the *tie-breaker* label, which takes the third non-author rater's (R3) answer where the pair
  do not agree. The author rater is used only in a separate comparison.
- Development rows: the 372 contracts of the earlier Base sample, which the frame excludes.
- Derived label, unchanged from the published registration: *lure* when destination and call to
  action are both `yes`; *not a lure* when either is `no`; unresolved otherwise.

## 2. Models

The eleven open-weight models of `config/models.json`, identified by the SHA-256 of the manifest
that the pinned server serves for their tag (`served_manifest_sha256`; the runner refuses a model
served under any other digest). The inventory also records each model's default sampling
parameters, because requests carry only a seed. The rule is every model in the local store, one
tag per model. No hosted model. No quantisation arm.

Validity gate, applied on the development rows: a model passes when at least 95% of its answers at
repeat 0 are valid under `llr.prompt.parse_answer`. A model that fails is run and reported, is not
interpreted, and has no vote in the panel of section 6. Decided on 2026-12-05: the threshold stays
at 95%. Every model gave 372 valid answers of 372 at repeat 0 of the development pass, so the gate
only guards against a model that breaks.

## 3. Instrument

`llr/prompt.py`. The released rater instructions are given whole and unchanged, between a preface
and a closing paragraph on the answer format. One contract per request. The two strings are shown as
JSON literals. The reply is constrained to the answer schema. Requests carry a seed and no other
option, so every model runs with its own defaults. An answer is valid only if it has exactly the
five fields and the released vocabulary; nothing is repaired. A reply that the server stopped at
its length limit is invalid whatever its text. An invalid answer is unresolved in every analysis
and is no vote.

Server: one Ollama server for every pass, started by `scripts/serve.py` from a pinned copy of
runtime 0.40.5 on the external drive (binary SHA-256 in `llr/server.py`), with one request at a
time, one model in memory and a context of 32,768 tokens unless a model's own defaults set a
smaller one. Its version and settings are part of every run's identity. **[DEV]** The wording of the preface and of the closing paragraph was left
unchanged by the development pass; the instrument digest fixes it.

## 4. Passes and seeds

| Pass | Items | Repeats | Use |
|---|---|---|---|
| development | 372 | 2 | gate, timing, instrument checks |
| sample | 408 | 5 | agreement, error rates, stability |
| frame | the other 5,206 | 1 | reading the whole frame |

Order (`scripts/queue_confirmatory.py`): the frame pass runs first, so that the sheet of the second
round can be built from the panel's votes while the sample pass runs; within a pass, models run
smallest weights first, one at a time.

Base seed of the model runs: 20270105. The development pass uses 20270101. The seed of repeat r is the base seed plus r. Repeat 0 is the
label of record of a model for a contract. An episode that ended in an error is requested again with
the same seed; the number of attempts is reported.

Development reference (fixed on 2026-12-04, before any development answer was compared with a
label): the development rows were rated by two raters under the earlier one-field codebook of the
published study. A row is *lure* when both gave `lure`, *not a lure* when one gave `legitimate`
and the other `legit` (the two sheets spell it differently), and is left out otherwise (unclear,
blank, `lure-nodest`, or disagreement). "Kappa with the development labels" is Cohen's kappa
between this reference and the model's derived label at repeat 0, over rows where both are
resolved. It ranks models for the compute rule and is not a result of the study.

Development pass (4 and 5 December 2026): eleven models, 372 rows, two repeats, 8,184 answers, no
error, no invalid answer, no reply stopped at the length limit (`results/development_report.json`).

Compute rule for the frame pass (decided on 2026-12-05 from the development timings). Every gated
model whose predicted time for one reading of the frame is at most 24 hours reads it; the others
rate the published sample only and are named (`llr.development.frame_readers`). The draft rule
ranked models by their kappa with the development labels when one model exceeded 24 hours and took
them until the predicted total reached 120 hours. It was replaced because those kappas (0.95 to
0.99) differ by one to three rows of 340 and do not separate the models, so the ranking would have
let one slow model displace several fast ones on differences without meaning. Applied to the
development timings, nine models read the frame (about 64 hours in all) and `deepseek-r1:32b` and
`qwen3.6:27b` rate the published sample only. The panel of section 6 is the set of gated models that
read the frame.

## 5. Analyses on the published sample

A1. Agreement. Cohen's kappa between each model (repeat 0) and each of the three non-author raters,
for destination, call to action, purpose and the derived label, over rows that both resolve. The
reference is the range of kappa over the three pairs of human raters. Reading fixed now: a model is
*inside the human range* on a field when its mean kappa with the three raters is at least the lowest
kappa between two human raters, and *below the human range* otherwise. Intervals come from a
bootstrap over rows within strata. Agreement above the human range is not called accuracy.
Fixed on 2026-12-04 (implemented in `llr/agreement.py`): for the three fields every answer of the
vocabulary is a category, `unclear` included, and a row counts when both raters have an answer
(an invalid model answer is none); for the derived label a row counts when both are resolved.

A2. Error rates against the tie-breaker reference, with exact binomial intervals and, beside them,
design-weighted values: the false-positive rate on the human-negative rows of the unflagged band;
the sensitivity on the human-positive rows of the flagged band; the sensitivity on the human-positive
rows of the weak band, which the rule missed. The same against the agreed label, as a check.
Rows whose model label is unresolved are left out of each rate and their number is given beside
it. Design weights are the inverse sampling fractions of the rows' strata.

A3. Stability. For each model, the share of rows whose derived label at repeat 0 differs from that
of at least one other repeat, and Fleiss' kappa over the five repeats. *Unresolved* (including an
invalid answer) counts as a label of its own here, so a model that alternates between a label and
no label is unstable; rows lacking an answer at some repeat are left out and counted. For the four
models that are not reproducible under a fixed seed (section 10, item 3a) the result is reported as
change between runs.

No ranking of models is claimed. Differences are reported with their intervals.

## 6. The second human round

Size: at most 300 rows, in one sheet, under the released protocol and web page, unchanged. Three
groups, shuffled together with seed 20270107; the sheet shows `row_id`, `name` and `symbol` only.

- G-weak. All 73 weak-band contracts outside the published sample.
- G-random. 100 unflagged contracts drawn at random from those outside the published sample, with
  seed 20270106. The number per stratum raises the lowest sampling fraction first
  (`llr.estimators.equalising_allocation` on the labelled rows of the tie-breaker reference).
  Within a stratum the draw is simple random sampling without replacement. It does not look at any
  model answer.
- G-model. Panel votes: for every unflagged contract of the frame, in or outside the sample, the
  number of gated panel models whose label of record is *lure*. The set H holds the 127 contracts
  with the most votes among those with at least one vote; ties are broken by a shuffle with seed
  20270108. Contracts of H that already have human labels, or that fall in G-random, are not added
  twice. If fewer than 127 contracts have a vote, H is smaller and nothing replaces them.

Raters (decided on 2026-12-05): a pair of two raters who are not authors, and a tie-breaker who is
an author of this paper. Each of the three rates every row of the sheet. The tie-breaker's answers
enter the reference only where the pair do not agree, so an author's judgement decides no row on
which the two non-authors agree; in the published sample the reference came from non-authors only,
and the paper states this difference. Until the tie-breaker has handed in the sheet, the
tie-breaker does not open any model answer, the panel votes, or the development and seed reports;
the sheet does not show which group a row comes from. The tier of every rater is recorded before
any returned sheet is opened, as in the published study. No rater is named in the repository, the
records or the manuscript; only the tier is given. Labels are derived as in section 1.

## 7. Analyses after the second round

B1. Confirmed lures. The number of contracts of H whose human label is *lure*, and the same count
among the random rows of the unflagged band (the 231 labelled rows of the published sample and
G-random). Reading fixed now: *the panel found lures that the rule missed* if at least one contract
of H is a lure by the tie-breaker label; *it found none* otherwise. Either outcome is reported.
Because the tie-breaker of the second round is an author, B1, B3 and B4 are also reported with the
agreed label of the non-author pair alone (rows where the pair disagree are unresolved there), as a
reading in which no author's answer counts.

B2. Yield. Lures per rated row in H and in G-random, each with an exact binomial interval, and a
one-sided Fisher exact test at the 5% level of a higher yield in H. The test is secondary.

B3. Bound on undetected lures. H is a fixed subset of the frame, chosen without reference to which
contracts were drawn at random, so within each stratum the random rows outside H are a simple random
sample of the contracts outside H. The upper bound on lures in the unflagged band is the number of
lures in H (unresolved contracts of H counted as lures) plus `llr.estimators.upper_bound` over the
strata outside H. That function is exact when no random row is a lure and conservative otherwise;
its coverage is at least the stated level in both cases. A random row whose human label is
unresolved is treated as not sampled, which is the assumption of the published analysis, and the
bound with every such row counted as a lure is reported beside it. Stated now: reading the frame
with models barely changes this bound, because only human labels on random rows can lower it.

B4. Weak band. With all 142 contracts rated, the number of lures the rule missed there is a count,
not an estimate, apart from unresolved rows, which are reported.

B5. Recall of the published rule. Reported as the interval between two bounds, each one-sided at
97.5% so that the pair holds at 95%: an upper bound on the non-lures among flagged contracts and the
upper bound of B3. No point estimate of recall is given beyond the published one.

## 8. What is not registered

A small set of constructed strings that carry an instruction for the reader (for example a name that
tells the reader which answer to give) may be rated by the models as a check of the instrument. It
is exploratory, uses no row of the frame, and is reported apart.

## 9. What will not be claimed

- A model's negative label is not evidence that a contract is not a lure.
- No estimator, selection design or bound is presented as new.
- No general statement about language-model raters beyond this frame, codebook and rule.
- No statement that the published results are wrong: the published intervals describe the labelled
  rows, and this study adds a bound for the band in which no lure was observed.

## 10. Points settled before the freeze, and what was left open

1. Left open, as it does not change any analysis: when the second round is rated. The raters'
   tiers are decided (section 6); the two non-author raters of the pair are still to be found.
2. The **[DEV]** items of sections 2, 3 and 4 were decided on 2026-12-05.
3. Decided on 2026-12-05: five repeats on the published sample are kept (predicted about 66 hours
   for the eleven models, of which 30 for `qwen3.6:27b`).
3a. Checked on 2026-12-05 (`scripts/check_seed.py`, `results/seed_check.json`): the first 20
   development requests of repeat 0 of every model were sent again unchanged. Seven models gave the
   same reply and the same reasoning byte for byte in 20 of 20. The three models on the MLX runner
   did not (`gemma4:31b` same reply in 15, `nemotron-3.5-lightning:30b` in 12, `qwen3.8:27b` in 15,
   same reasoning in none), and `gpt-oss:20b` gave the same reply in 20 but the same reasoning in
   one. In none of the 220 requests did a coded field or the derived label change; the differences
   lie in the reasoning, the notes field and the layout of the reply. Consequence fixed now: for
   these four models section 5 A3 measures change between runs, not only the effect of the seed,
   and the paper says so; for the other seven a repeat differs from repeat 0 only through its seed.
4. Settled on 2026-12-05: the bound on non-lures among flagged contracts in B5 reuses the published
   study's procedure unchanged, `stratified_exact_upper_bound` of the group's `analysis/src/stats.py`
   (exact inversion of the hypergeometric test of the total over strata, sampled without
   replacement), at one-sided level 97.5%, over the flagged strata of the published sample: the
   events are the rows that the tie-breaker reference labels *not a lure*, among the rows it
   resolves. Beside it, as in the published study, the worst case counts every drawn row that the
   reference leaves unresolved as a non-lure.
5. Left open, as it concerns the text and not the analyses: the sources still owed after the reading
   of 2026-11-18 (`docs/CITATIONS_LOG.md`, last section).

## 11. Deviations

None.
