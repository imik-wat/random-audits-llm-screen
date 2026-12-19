# Deviations from the registration

This file lists every departure from the frozen registration (`docs/PREREG.md`, freeze record
`docs/prereg_freeze.json`) with its date and the reason. A second section lists decisions on points
that the registration did not settle and that were taken after the freeze.

The registration asks for deviations to be recorded in its own section 11. They are recorded here
instead, so that the registration keeps the digest held by its freeze record and its timestamp
proof. Section 11 of the registration therefore still reads "None", and this file takes its place.
Entries are added and never edited in place; a correction is a new entry. Times are UTC.

## 1. Departures

### D1. The tier of one rater was recorded after the sheet had been opened (12 December 2026)

Registration, section 6: "The tier of every rater is recorded before any returned sheet is opened."

The first returned sheet of the second round arrived at 11:20 without a stated rater, and its file
name carried initials other than the rater's own. It was opened and checked against the blinded
sheet (rows, order, strings, answer vocabulary) before its tier was known. The tier (a rater of the
pair, not an author) was recorded at 11:22 in `results/second_round_tiers.json` (commit `ff14eb8`).
It was given from who had rated the sheet, as stated by the corresponding author, and not from the
answers. The tiers of the two other raters were recorded before their sheets arrived.

Why it is listed: a tier chosen after the answers have been seen could decide which answers enter
the reference. Here the tier follows from who rated the sheet. The analysis code requires two raters
of the pair who are not authors and one tie-breaker, and the tier record names no rater.

### D2. The rating page was served with two additions (12 December 2026)

Registration, section 6: the second round runs "under the released protocol and web page,
unchanged".

The recorded page (`index.html`, SHA-256 `b2eed217f513500d90ed4578dd2b2e4360035a9b64ccc51b2295347febd34de5`,
as in `results/second_round.manifest.json`) was served to the raters from a private page of a
hosting service, with two additions: a document header before the page (document type, language,
character set and viewport) and one line of metadata after the title that describes the page to the
host. The served file has SHA-256 `6d36b69cfa3046322664aa103d32bf954674a8a1ec680d99ba74c3429163bdf2`.
Removing the two additions gives the recorded page byte for byte (checked when the page was served
and again when this file was written; the record is kept with the sheet outside the repository, in
`second_round/served/served.json` of the runs folder). The protocol text, the questions, the answer
options and the rows were unchanged.

Reason: the host needs a complete document with a description of the page.

## 2. Points the registration did not settle

### S1. An episode that timed out twice (12 December 2026)

Registration, section 4: "An episode that ended in an error is requested again with the same seed;
the number of attempts is reported." The registration sets no limit on the number of attempts.

Episode `sample|deepseek-r1:32b|r0154|0` timed out at the time limit of the run (600 s, part of the
run's identity) at its first attempt, started at 17:56:52 on 11 December, and again at its second
attempt, started at 09:51:41 on 12 December with the same seed and the same request (request
SHA-256 `e533b456fe8b6b1db320add3c1e9ae1c86655c9e10c7c040076461443c309736`). Both attempts are kept
in the episode records. The episode was stopped at two attempts, because a longer time limit would
change the run's identity. `deepseek-r1:32b` rates the published sample only and has no vote in the
panel. It has an answer for 2,039 of its 2,040 episodes of the sample pass, and the paper reports
this one as without an answer, with its two attempts.

### S2. Points of the analyses after the second round settled in code (12 December 2026)

The analyses B1 to B5 (registration, section 7) left the following points open. They were settled in
the analysis code, committed at 12:47:01 (`be32bde`). That was after both sheets of the pair had
been received and seen, and before the tie-breaker's sheet arrived and before any analysis was run.
The code was run once, on the three sheets (`1eaf26a`).

- B2: a row whose label is unresolved counts as not rated, and the number of such rows is given.
- B3: one-sided at 95% on its own, and at 97.5% inside B5.
- B3: a stratum with contracts outside H but no random row outside H would add all its contracts.
  No such stratum arose.
- B5: the lower end of recall combines the two 97.5% bounds (jointly 95%); the upper end uses the
  labels seen, with every flagged contract counted as a lure.
- The bound of B3 without H is reported as a description, not as a registered result.

### S3. Points of the analyses on the published sample settled in code (12 December 2026)

The analyses A1 to A3 (registration, section 5) left the following points open. They were settled in
`llr/sample_analysis.py` and `scripts/analyse_sample.py`, committed together with this entry before
the analysis was run. The statistics themselves are those of `llr/agreement.py`, committed on 4
December (`abd22b0`), before any confirmatory answer existed. The assembly code was written after the
sample pass had ended. Two things about its outcomes had been seen by then: the counts of valid,
invalid and failed requests that the queue printed for each run, and the panel's labels of record on
the 234 sampled contracts of the unflagged band, which were read to build the sheet of the second
round (registration, section 6). The description of that round reports that no panel model labelled
any of them a lure. For the nine panel models the number of lure labels in the false-positive rate of
A2 was therefore known to be zero before A2 was run.

- Answer of record of an episode: its one answered record, valid or invalid. An episode with failed
  attempts only has no answer. Two answers for one episode are refused.
- A1: a row without a valid model answer at repeat 0 has no model answer for any field.
- A1 intervals: percentile, 95%, from 5,000 bootstrap replicates (as the published study's
  design-based intervals) that resample rows with replacement within the 48 strata (chain and
  stratum) of the published design, seed 20270120. Every statistic uses the same seed, so all are
  computed on the same resampled rows. A replicate in which a statistic is undefined is dropped, and
  no interval is given when more than half are dropped.
- A1 intervals are given for the kappa of each pair of human raters, for each model's mean kappa with
  the three raters, and for the difference between that mean and the kappa of the human pair that is
  lowest on all rows. That pair is held fixed in every replicate. The registered reading uses the
  point values only.
- A2: a row without a model answer at repeat 0 counts as unresolved, as an invalid answer does, and
  its number is also given apart. Exact intervals are two-sided at 95%. Design weights use every
  sampled row of the stratum.
- A3: the class of each model, effect of the seed or change between runs, is the one that
  registration section 10, item 3a states. The script checks it against `results/seed_check.json`.
- All eleven models are analysed, the two that rate the published sample only included, and each is
  marked as a member of the panel or not.

## 3. Analyses added after the registered results

Entries here are not registered analyses. Each one gives its definitions, where its code is, and what
was known of its outcome before it was run.

### P1. Model answers against the human labels of the second round (12 December 2026)

Added after the analyses A1 to A3 and B1 to B5 had been run. The labels
of the second round were never published, so this asks whether the agreement seen on the published
sample also holds on rows whose labels no model can have seen. Definitions are in
`llr/posthoc_agreement.py`, run by `scripts/posthoc_agreement.py`. Both were committed with this entry
before they were run on any answer.

- Rows: the primary set is G-weak with G-random (the rows chosen without any model answer); all
  rows of the round, H included, are given second, since H was chosen by the panel's labels. For
  comparison, the published rows of the weak and unflagged bands.
- Models: the nine panel models, the only ones that rated the frame. Answer of record: the frame
  pass (one repeat) on the rows of the round, the sample pass at repeat 0 on the published rows.
- X1: the statistics of A1 per field and on the derived label, against the pair and the
  tie-breaker of the round, and against the three published raters on the published rows.
  Intervals: 5,000 bootstrap replicates, seed 20270121, rows resampled within groups (round) or
  within the published strata (published rows). The categories each rater and model gave are
  counted, so that an undefined or zero kappa caused by a single label on every row shows as such.
- X2: per model, the lure labels among the rows that the tie-breaker reading calls not a lure, with
  exact intervals, unweighted, for G-weak, G-random, both, and the published rows of the two bands.
- No test compares the round with the published rows: the raters, the strata and the selection
  differ, so a difference would not isolate the effect of publication.

Known before it was run: every human label of the round and the results of B1 to B5; the kappa of
each pair of raters of the round per field on all its rows (the description of the round), where
the pair's kappa on the derived label is undefined; that the tie-breaker reading labels no row of
G-weak or G-random a lure; that only 14 unflagged contracts received a vote of the panel, all of them
in H, so that no panel model labelled any row of G-random a lure (X2 on G-random is zero for every
model); that no panel model labelled any published row of the unflagged band a lure (S3); the votes
on the two rows the pair split on; and the results of A1 to A3, which include the models' labels on
the published lures of the weak band but not on its other rows. Not seen: any answer of a model to
a field on a row of the round, any model label on a row of G-weak, and any statistic of agreement
between a model and a human rater on the rows of the round or on the published rows of the two
bands alone.

### P2 to P5. Analyses added after the registered ones (13 December 2026)

Added after every registered analysis and P1 had been run, when the study was presented as a design
for model screens with random human audits. None is a registered analysis. Each was committed with this
entry before it was run.

P2, the rule as a rater on the published sample. Code `llr/posthoc_rule.py`, run by
`scripts/posthoc_rule.py`, output `results/posthoc_rule.json`. The released detector (the copy
that rebuilt the frame) reads the name and symbol of every published row and answers the
destination and the call to action yes or no: a destination when it finds a suspect domain, a
messaging or shortener host, or an explicit scheme; a call to action when it finds an imperative
or reward word, a Telegram handle or a price pattern. Its derived label is a lure when both are
yes. The run refuses to continue if the band these answers give differs from the band of the
published design on any row. The statistics are those of A1 (Cohen's kappa with each of the three
published raters, the mean, the reading against the lowest human pair, the difference from that
pair), on the destination, the call to action and the derived label; the purpose is not assessed,
since the rule gives no answer to it. Bootstrap: as A1 (5,000 replicates, seed 20270120, rows
resampled within the 48 published strata), so the human ranges are those of A1. Known before it
was run: the counts of Table 1, from which the agreement of the rule's derived label with each
reference can be computed, and the A1 results of the models; not computed: any kappa of the rule
with a single rater, on any measure.

P3, the yield test of B2 with the shared advertisement counted once. The two lures of H in the
tie-breaker reading carry one name and one Telegram handle (`results/second_round_description.json`).
Counting them as one unit, H holds 13 units with one lure against G-random's 100 rows with none;
the one-sided Fisher p value of the registered test (`llr.second_analysis.fisher_greater`) is
computed on these counts by `llr/posthoc_numbers.py`. Known before: every count it uses.

P4, model publication dates against the date the published labels became public. Input
`config/model_publication.json`: for each model, the vendor repository and the creation date that
the Hugging Face API reported for it on 13 December 2026, or none where no repository was found;
and the date on which the answer key of the published sample was first committed to the release
and archived (28 October 2026; Zenodo record 23722352 created 2026-10-28T06:49:56Z). Script
`scripts/model_dates.py` checks the file and counts the models, and the panel models, whose
repository was created before that date; output `results/model_publication.json`. A repository's
creation date is not a statement of the training data. A model whose weights were published
before the labels existed in public cannot have been trained on them, unless the weights served
were replaced later, which was not checked except for one model whose weights match a copy
pulled on 22 June 2026.

P5, a simulation of the design on the frame's unflagged band. Code `llr/simulation.py`, run by
`scripts/simulate_design.py`, output `results/design_simulation.json`. It uses no label and no
model answer: only the strata of the band (4,600 contracts, 19 strata) and the number of published
sampled rows in each. Fixed in the code:

- Truth: K lures, K in {0, 1, 2, 5, 10, 20, 50}, placed at random among the contracts of the band
  (placement `uniform`), or among the contracts of the strata whose published sampling fraction is
  at most the median of the band's strata (placement `low fraction`).
- Published rows: in each replicate a simple random sample of the published size in each stratum,
  every row resolved and labelled as the truth.
- Human budget of the second round in the band: 114 rows, the size of G-random and H in the study.
- Strategy `random`: 114 further random rows outside the published rows, allocated by the
  registered rule (`llr.estimators.equalising_allocation`), drawn without replacement in each
  stratum.
- Strategy `screen`: a screen flags each lure outside the published rows with probability s, s in
  {0, 0.5, 0.9}, and each other contract outside them with probability f, where f gives 12 expected
  false flags, the number of non-lures in H in the study (12 over the contracts outside the
  published rows). The flagged contracts form H and are rated in full. The rest of the budget,
  114 minus the size of H, goes to random rows outside the published rows and outside H, by the
  same allocation over the contracts outside H; when H is larger than the budget no random row is
  added and H is still rated in full.
- Bound: the registered code of B3 (`llr.second_analysis.b3`), one-sided 95%, on the truth as
  labels: the lures of H counted, the rest bounded from the random rows (published and new)
  outside H, exact when none of them is a lure and conservative otherwise.
- Comparison: a one-sided 95% normal bound, the lures of H plus the stratified expansion estimate
  of the lures outside H from the same random rows, plus 1.645 standard errors with the finite
  population correction; with no lure among the random rows its standard error is zero.
- Outputs per cell: coverage of each bound (the share of replicates in which it is at least K)
  with its Monte Carlo standard error, mean bound, mean excess over K, mean lures found by the
  second round (in H and in its random rows), mean size of H.
- Replicates: 2,000 per cell; seed 20270122, one generator per cell derived from the seed and
  the cell's position.

Known before P5 was run: the registered bound and the facts of Section 3 of the paper. Not run on
any configuration before this entry was committed, apart from the unit tests on small made-up
bands.

### P6. The bound when random rows show lures, and the published allocation (13 December 2026)

Added after P2 to P5 had been run, to state how far the conservative form of the bound lies from
the exact maximum when a random row is a lure, and what the published sample's rows would give
under proportional allocation.
Not a registered analysis. Committed with this entry before it was run.

Code `llr/posthoc_exact.py`, run by `scripts/posthoc_exact.py`, output
`results/posthoc_exact.json`. It reads no model answer. From the registered B3 code
(`llr.second_analysis.b3`, tie-breaker reading) it rebuilds two per-stratum tables of the
unflagged band: `final` (H and the random rows of both rounds; the script refuses to continue if
its bound differs from the registered B3) and `published` (no H, the published random rows only).
For each table:

- The exact zero-event bound from the resolved random rows, and the limit
  log(1/alpha) / min_h (n_h / M_h), which that bound stays below (Proposition 5 of the paper).
- For every way of counting some of the unresolved random rows as lures (they are all published
  rows): the conservative bound of record (`llr.estimators.upper_bound`) and a lower limit on the
  exact bound, the total of an admissible split found by a search. A split k is admissible when the
  chance of at most t sampled lures, P_k(T <= t), with t the number counted, exceeds alpha (by a
  margin of 1e-12, so that a tie with alpha is never admitted through rounding); P_k(T <= t) is
  computed by convolution of the strata's hypergeometric laws truncated at t. The search starts
  from k = x, adds one lure at a time where P_k(T <= t) stays largest, and when no addition is
  admissible moves one lure between strata if that raises P_k(T <= t), then tries again. The exact
  bound lies between the two values. The search is not shown to find the maximum.
- For `published` only: the zero-event bound if the same number of resolved rows had been
  allocated in proportion to the strata's sizes (largest remainder, at least one row each).

One-sided 95% throughout. Known before it was run: the registered B3 (50; 160 with the unresolved
random rows counted as lures; 279 from the published sample) and the planning record of the
second round (`results/second_round_planning.json`, which gives the exact bound and the
conservative bound if one added row is a lure, by budget). Not run on the application's data
before this entry was committed; the unit tests use small made-up strata.

Also reported with P6, from files that already exist and without new
computation: that each of the three raters of the second round, on their own answers, labelled no
row of G-random a lure (`results/second_round_description.json`, `raters`); and the Monte Carlo
standard errors and mean normal bounds of P5, which `results/design_simulation.json` records for
every cell.

Note added after the run (13 December 2026): the entry above calls the fraction limit
"Proposition 5 of the paper"; in the revised paper it is the second statement of Proposition 2.
Nothing else in the entry changed. P6 ran once; its output agrees with the registered B3 (48
outside H; 158 outside H with the three unresolved random rows counted as lures) and with the
planning record (279).

### P7. The exact bound when random rows show lures, and a comparison of the two rounds (13 December 2026)

Added after P6 had been run, to give the exact bound when a random row is a lure, computed by an
algorithm whose running time is reported; to ask whether the rows of the two human rounds can be
read as exchangeable, given the lures and unresolved rows of the weak band in each round; and to
give the bound on lures not yet found. Not a
registered analysis. Committed with this entry before it was run on any data of the study; the
unit tests use made-up strata and bands.

Code `llr/exact_bound.py` (the exact bound), `llr/posthoc_rounds_exact.py` (the simulation wrapper
and the round comparison), run by `scripts/posthoc_rounds_exact.py`, output
`results/posthoc_rounds_exact.json` and its manifest. It reads no model answer.

The exact bound. For strata `(M_h, n_h, x_h)` with `t = sum x_h`, the largest total of a split
`k` (`x_h <= k_h <= M_h - n_h + x_h`) whose chance `P_k(T <= t)` exceeds alpha by more than
1e-12 (as in P6), `T` the total of independent hypergeometric counts. Computed by dynamic
programming over the strata, in descending order of sampling fraction, with three prunings that
leave the result exact: a state whose chance is at most alpha is dropped; a state is dropped when
another, with a partial total at least as large, has a distribution function at least as large at
every point up to `t`; and a state is dropped when a bound of Markov's inequality with Hoeffding's
comparison over the strata still to come shows that no completion can exceed the total of an
admissible split found by the search of P6. Partial totals are capped at the conservative bound of
record. The code checks the result against enumeration in exact rationals in its tests. Measured
before this entry on strata shaped like the unflagged band after the second round (sizes only, no
label): 0.24 s, 5.8 s, 6.2 s, 50 s and 282 s for one to five positives seen.

A. Application. For the `final` and `published` tables of P6 (tie-breaker reading), for every way
of counting some of the unresolved random rows as lures: the exact bound, the conservative bound
and P6's lower limit, with the running time. The registered bound (no random row a lure) is also
recomputed by the programme.

B. Simulation. The band, cells, seed and code of P5 (`llr.simulation`, unchanged), the first 200
replicates of each cell (the same replicates as the first 200 of P5, from the same generator). In
every replicate: the bound of record; when random rows show at least one lure, the search of P6;
when they show one to three, the exact bound. Per cell: mean and coverage of the bound of record
over the 200 replicates; the number of replicates with one to three lures seen and with more; on
the first, the mean and largest amount by which the bound of record exceeds the exact bound, and
in how many the search reached it; on the second, the mean amount by which it exceeds the search
total (an upper limit on its excess); running times (median, 99th percentile, largest). Also
reported, from `results/design_simulation.json` without new computation: the mean bound minus the
mean lures found, a bound on the lures not yet found.

C. Rounds. In the weak band, the rows rated in the published sample against the rows of G-weak; in
the unflagged band, the published random rows against G-random. For lures (resolved rows only)
and for unresolved rows, in the tie-breaker reading (published tie-breaker reference, second-round
tie-breaker reading) and in the pair reading (published agreed reference, second-round pair
reading): the counts in each round and the chance, if the rows of the two rounds were
exchangeable within each stratum of the band, that the published rows hold at least as many as
they do (a sum of independent hypergeometric counts, computed exactly). One-sided, in the direction
of the difference already seen without strata. A description; nothing is decided by it.

Known before it was run: the results of P5 and P6, the registered B3 and B4, the counts of the
weak band in the results of the second round, and the timings above.

### P8. A finite-sample stratified comparator in the simulation (13 December 2026)

Added after P7 had been started, to compare the bound of record with a bound that is also exact in
finite samples and valid for every placement of the lures, but built from one exact bound per
stratum. Not a registered analysis. Committed with this entry before it was run. Definitions:
`llr/comparators.py`; script: `scripts/posthoc_comparators.py`.

Definition. In every replicate of P5 (its band, cells, seed and 2,000 replicates per cell, from the
same generators, through the code of `llr.simulation`, unchanged), from the table of the bound of
record: the m strata outside H that hold random rows, each with M_h contracts outside H, n_h random
rows and x_h lures among them; the lures of H; the contracts of strata without random rows. In
each of the m strata, the largest k from x_h to M_h - n_h + x_h such that P(X <= x_h) > alpha / m
for X hypergeometric with M_h units, k of them lures, and n_h draws, computed in exact integer
arithmetic, with alpha = 0.05. The Bonferroni bound is the sum of these m values, the lures of H
and the contracts of strata without random rows, which are counted as in the bound of record. By
the union bound it covers K with probability at least 1 - alpha for every placement. Per cell:
its coverage (share of replicates in which it is at least K) with the Monte Carlo standard error,
its mean, and the number of replicates in which it is below the bound of record; the coverage and
mean of the bound of record, recomputed and checked equal to those of P5.

Not added: a design that sets strata from the panel's vote count. In the study every contract with
a vote is in H and labelled in full, and every other contract has no vote; the simulated screen is
binary in the same way. Strata formed from the vote count therefore give the design already
studied.

Known before it was run: the results of P5 and P6, the application results of P7 (part A, in its
log of progress), and Proposition 4: when no random row is a lure, no count-based bound that is
valid for every placement is lower than the exact bound. Before the commit, the code was tried on
the band with 20 and then 60 replicates per cell (32 of the 56 cells in the second trial), and
the output of that trial was seen: the Bonferroni bound covered in every trial replicate and was
about 1,000 at K = 0, against 45 for the bound of record. Nothing in the definition or the code
was changed after the trial.

### P9. The panel's votes on the screened set and the cost of the screen (13 December 2026)

A description from existing records, added with P8; nothing is decided by it. Definitions:
`llr/screen_votes.py`; script: `scripts/describe_screen.py`. The panel's labels of record on the
unflagged band are rebuilt as the sheet builder built them, and the votes must equal those of the
sheet's key. For each contract of H: the number of panel models whose label of record is a lure,
which models, and its label in the tie-breaker and in the pair reading of the second round. For
each threshold of one to nine votes: the contracts with at least that many votes and the lures and
unresolved rows among them in each reading. For each panel model: the contracts of the unflagged
band it labelled a lure and the lures among them in each reading. The machine hours of the panel's
frame pass and its number of requests (from `results/design_record.json`), and the minutes each
rater of the second round reported for the sheet with its number of rows (from
`results/second_round_tiers.json`; the minutes are reported, not measured).

Known before: the distribution of votes on H (`results/second_round_description.json`) and B1 in
both readings.

### P10. The alternative annotator test on the published sample (13 December 2026)

Added after P8 and P9, while P7 was running. Not a registered analysis. Committed with this entry
before it was run. Definitions: `llr/alttest.py`; script: `scripts/posthoc_alttest.py`. It applies
the alternative annotator test of Calderon, Reichart and Dror (ACL 2025, Section 3, Appendix B.1
and Algorithm 1, read in full for this entry) to the three non-author raters of the published
sample, and asks whether a model, or the rule's own answers, aligns with the other raters at least
as closely as the rater it replaces.

- Rows: the 408 published rows, unweighted, as A1. Raters: R1, R2 and R3, who rated every row.
  Judges: the eleven models at repeat 0 (the answers of A1), on the destination, the call to
  action, the purpose and the derived label; the rule's answers of P2 on the destination, the call
  to action and the derived label (it gives no purpose). Categories: the answers of the protocol
  (yes, no, unclear; solicit, name, unclear) and, for the derived label, lure, not a lure and
  unresolved. A row without a valid answer of the model is left out for that model, so the test
  uses the rows the judge and all three raters labelled.
- For each judge, measure and left-out rater j: the alignment of a value with the other two
  raters is the share of them that gave the same value (0, 1/2 or 1). W_f = 1 when the judge's
  alignment is at least the left-out rater's, W_h = 1 when the left-out rater's is at least the
  judge's (a tie counts for both), d = W_h - W_f per row. rho_f and rho_h are the means of W_f and
  W_h. The null hypothesis rho_f <= rho_h - epsilon is tested against rho_f > rho_h - epsilon by the
  one-sided paired t-test of the paper: t = (mean(d) - epsilon) / (s / sqrt(n)), s the sample
  standard deviation of d, p the lower tail of Student's t with n - 1 degrees of freedom (n is
  over 30 for every judge). When every d is equal (s = 0), which the paper does not cover, p is 0
  if mean(d) < epsilon and 1 otherwise. The three p values of a judge and measure are corrected by
  the Benjamini-Yekutieli procedure at q = 0.05 (Algorithm 1). The winning rate omega is the share
  of the three raters whose null hypothesis is rejected; the judge passes when omega >= 0.5, that
  is, against at least two of the three. The average advantage probability is the mean of rho_f.
- epsilon: 0.15 is the reading of record, the paper's value for skilled annotators (trained
  workers following a protocol); the raters followed the published written protocol and their
  expertise is not recorded. 0.10 (crowd workers) and 0.20 (experts) are reported beside it.
- Reported per judge and measure: n, rho_f, rho_h, t and p per left-out rater, the rejections,
  omega, whether the judge passes at each epsilon, and the average advantage probability.

Known before it was run: the results of A1 to A3, P1 and P2 (kappas of every model and of the rule
with the three raters, the lowest pair kappa per measure, the counts of A2), and the answers each
rater gave. Not seen: any of the quantities above.

### P11. When the registry published the weights that were served (13 December 2026)

Added after P10, while P7 was running. Not a registered analysis. Committed with this entry before
the registry was asked about any model but one (below). Definitions: `llr/registry_dates.py`;
scripts: `scripts/fetch_registry_manifests.py` (makes the requests and writes the record
`config/registry_manifests.json`) and `scripts/registry_dates.py` (reads the record, makes no
request, writes `results/registry_dates.json` and its manifest). P4 dates the vendors'
repositories, which may hold other weights now than the ones served; the model registry
identifies the served weights by the digest of their manifest and gives a push time for it.

- Request: for each of the eleven models, one HEAD request for the manifest of its tag,
  `https://registry.ollama.ai/v2/library/<name>/manifests/<tag>`, with the headers
  `Accept: application/vnd.docker.distribution.manifest.v2+json` and `User-Agent:
  llr-registry-check/1`. A network error or a status of 500 or more is tried again, at most three
  attempts in all, five seconds apart; every attempt is recorded with its UTC time, status and the
  two response headers `ollama-content-digest` and `ollama-push-time` (Unix seconds). The last
  attempt is the answer. No other header and no body is kept.
- A model is matched when the registry's content digest equals the digest that the pinned server
  reported and the runner checked (`served_manifest_sha256` of `config/models.json`). A matched
  model whose push time is before 2026-10-28T00:00:00Z, the first second of the day on which the
  labels of the published sample became public (P4), ran weights that were in the registry before
  the labels existed in public ("before"). A matched model pushed later is not decided by this
  check ("after"): a tag pushed again with the same content may carry a later time. Any other
  answer (another digest, a missing header, a status other than 200, an error) leaves the model
  unchecked ("not matched"); the request is not varied to obtain a match.
- Reported: per model the class, status, both digests and the push time in UTC; the counts of
  the three classes over the eleven models and over the nine panel models; the earliest and the
  latest push time of the models before. A push time orders the weights against the labels; it
  says nothing else about the training data.

Known before: the repository dates of P4, and the answer to one request made to see whether the
registry gives any date: for `gpt-oss:20b`, the content digest equal to the served one and the push
time 1791558991 (2026-10-09T15:16:31Z). That request used the `curl` client's User-Agent. Not seen:
the answer for any other model.


### P12. The running time of the exact bound (14 December 2026)

Added after P11, to measure how the programme of Proposition 5 scales with the positives seen
and the strata, and what each pruning rule contributes. Not a registered analysis. Committed with
this entry before it was run, and run after P7 had ended, so that the times of P7 were not
disturbed. Definitions: `llr/scaling.py`; script `scripts/posthoc_scaling.py`,
which writes `results/posthoc_scaling.json` and its manifest. `llr/exact_bound.py` is not
changed: it stays the code that the results of P7 and P8 record, and a test compares its SHA-256
with the one in the manifest of P7. The level rule alone is the programme's own `prune=False`. To
switch off the second rule (dominance) or the third (the suffix bound) alone, `llr.scaling.rules_of`
replaces one helper of that module while the call runs, in the run's own process, and restores it:
the dominance filter by one that keeps every state, the suffix bound by the bound 2 on every
chance, which is valid and drops no state. The tests check that every choice of rules equals
enumeration in rationals on small cases, and that all rules is the call of record (same bound,
split, largest front and states).

- Inputs: design shapes and made-up positives only; no label, no model answer and no result is
  read. The frame grid uses the 19 strata of the unflagged band with the rows of the published
  sample (sizes and published rows from `data/frame.jsonl`, as the simulation builds them), with
  1, 2, 3, 5, 10 and 20 positives placed in the least sampled strata first or in the most sampled
  first (strata sampled in full are skipped). The strata grid uses 1, 2, 3, 4, 6, 10, 20 and 40
  strata of 60 units with 3 sampled each, and the fraction grid 10 strata of 60 units with 1, 3, 6
  and 12 sampled each; both with 1, 2, 3, 5 and 10 positives added to the strata in turn. A
  combination with more positives than sampled units is not a case.
- Configurations: all rules (the programme of record), without dominance, without the suffix
  bound, the level rule only, and enumeration of every split in floating point with shared
  prefixes, run when there are at most one million splits (otherwise their number is recorded).
  Confidence 0.95; the cap is the conservative bound of record in every configuration.
- Running: one run at a time, each in its own process, in the order of `llr.scaling.cases`. A run
  of the programme of record is stopped after 600 s, any other after 120 s, and any run whose
  process holds more than 4 GiB when the parent looks (once a second) is stopped too, so that the
  study does not take memory that other work on the machine needs; within one grid,
  shape, placement and configuration the positives rise, and after a run that did not finish the
  larger counts of that sequence are not run. No run starts after four hours; what is left is
  recorded as not run. Times are wall-clock seconds of the computation on a machine shared with
  other work; the manifest records the machine, the library versions and the load average before
  and after.
- Reported: per case and configuration whether it finished (and if not, whether time or memory
  stopped it), the bound, the seconds, the largest front, the states kept and the peak resident
  size of the process; per case whether every configuration that finished returned the same
  bound. Descriptive only. A bound that differs between configurations would be an error of the
  programme and is reported as such.

Known before: the times of P7 on the strata of the application (for example 38 s for the worst
case with three positives) and in its simulation (at most 1,500 s per replicate on one core, at
most 51,467 states after the rules), since P7 ended at 04:13 on 14 December before this entry was
committed; while the tests were written, the
fronts of one case of three strata with two positives in each configuration, and that the suffix
bound alone on 18 strata shaped like the frame with two positives ran for more than two minutes in
a test that was then dropped; when the switch was rewritten on 14 December, the tests on small
made-up strata in each configuration. Not seen: any run of the three grids.

Interrupted first run (14 December 2026). The run started at 14:45 was ended by a restart of the
machine at about 15:57, before it wrote a result (the script writes only at the end). Its log
had been read up to that point: the whole frame grid (31 runs) and the strata grid up to 20 strata
with one positive (110 runs), with times, runs stopped at the time limit or at the memory cap, and
enumeration counts. The study was then run again from the start with the same code (commit
41df983), definitions and limits; nothing was changed after the log was read. The result of record
is that of the second run; the log of the first is kept beside the run logs.

Load during the run of record (14 December 2026, after the result was written). The second run
started at 16:02, when the load average of the machine over one minute was 9.96 and over five
minutes 24.69 (recorded in the manifest), after the restart. Two runs of the programme of record
on the frame, both made in the first half hour, differ from the same runs of the interrupted first
run by more than the noise of the clock: with the positives in the least sampled strata, t = 3 did
not finish within 600 s (500.84 s in the first run); with them in the most sampled strata, t = 1
took 13.23 s (0.09 s). The largest t that finishes within the time limit therefore depends on the
load near the limit, and the text says so. The result of record is not changed and no run is
repeated.

Timer of this study (found 15 December 2026, while P13 was written). The seconds of the programme
in P7 and P12 start after the search that gives its admissible split. The search was then timed on
the cases of P12 with one or two positives and on the frame cases up to five: at most 4.0 s (40
strata, two positives), at most 0.8 s on the frame. No statement of the text on P12 depends on it.
P13 times the whole computation.

### P13. The exact bound by a general solver (15 December 2026)

Added after P12, to compare the programme of Proposition 5 with an integer programming
formulation. Not a
registered analysis. Committed with this entry before it was run. Definitions:
`llr/solver_baseline.py`; script `scripts/posthoc_solver.py`, which writes
`results/posthoc_solver.json` and its manifest. `llr/exact_bound.py` is not changed.

- Formulation: the maximisation is written as a mixed-integer linear programme (one binary per
  stratum and value of `k_h`; continuous variables that carry the distribution function of the
  sampled positives from stratum to stratum), derived in the module. It is exact up to the
  solver's tolerances, and the tests compare it with enumeration in rationals.
- Solver: HiGHS, as shipped with scipy, with a relative gap of zero and its other options at
  their defaults. No other solver is tried.
- Configurations: the programme of record; the solver with the formulation and the conservative
  bound as a cap, which the programme has too; the solver with, in addition, the linear inequality
  of the conservative bound for each exponent of its grid, the total found by the search as a
  lower limit, and an order among identical strata (the programme does not use that order).
- Inputs: the 68 cases of P12, in the same order. Design shapes and made-up positives only.
- Running: one run at a time, each in its own process, at most 600 s and 4 GiB for every
  configuration. Within a sequence of P12 the positives rise, and after a run that did not finish
  the larger counts are not run. No run starts after ten hours. The times are wall-clock seconds
  of the whole computation on a machine shared with other work.
- Reported: per case and configuration whether it finished, the bound, the seconds and, for a
  solver run that did not finish, the upper limit it had proved; whether a solver's split, checked
  by the code of record, is admissible with the stated total; whether all bounds agree. The text
  gives the number of cases each configuration finished and how the times compare where more than
  one finished, whichever way the comparison goes. A bound that differs is an error and is
  reported as such. The result says nothing about other formulations or solvers.

Known before: P12; while the module was written, strata of 60 units with 3 sampled: the three
configurations agreed on one to three strata (the solver took up to 5.9 s, the programme at most
0.01 s), and on four strata with one positive neither solver configuration finished in 60 s (the
programme took 0.02 s). The order among identical strata was added to the third configuration
after that, to favour the solver. The unit tests on small made-up strata had passed.

Outcome (run of 15 December 2026, 5.6 hours, code of commit `c9ced69`). The programme finished 39 of
the 68 cases, the solver 16, the solver with the added rows 18; the 18 include the 16, and the 39
include the 18. No run ended in an error and the total budget cut none. The bounds differ in one
case, two strata of 60 units with 3 sampled and five positives: the programme gives 118, both
solver configurations 119. The programme is right. The only splits of total 119 have a chance of
exactly 1/20 in rational arithmetic, and the definition admits a chance above alpha only; the
solver's numerical tolerance admitted the tie, and the check of its split by the code of record
failed, as recorded in the result. In every other case that more than one configuration
finished the bounds agree and the solver's splits passed the check.

### P14. The simulation of the design with a screen that reads every unit (15 December 2026)

Not a registered analysis. Committed with this entry before it was run. Definitions:
`llr/screen_design.py`; script `scripts/posthoc_design.py`, which writes
`results/posthoc_design.json` and its manifest. The code and the results of P5, P7 and P8 are not
changed.

- Reason: in P5 the simulated screen did not read the rows of the published sample. The design of
  Section 3 and the screen of the application read every unit, and a sampled unit that the screen
  flags counts in H. P5 therefore simulated another design than the one proposed, the condition of
  Proposition 1 did not hold for it, and its statement that no screen gave a lower mean bound than
  random rows is a statement about that other design.
- Design: band, strata, budget (114 labels), false-flag rate per unit, placements, sensitivities
  and the number of replicates (2,000) of P5; K is also 100. The screen reads every unit. A flagged
  published row costs no label, every other flagged unit costs one, and the rest of the budget goes
  to random rows outside H. All strategies of a replicate use the same positives, published rows
  and random numbers of the screen, so their differences are paired.
- Bounds: the conservative bound (the rule of record); the total of the search, which is
  admissible, so that the exact bound lies between the two and the coverage of the search total is
  a lower limit on the coverage of the exact bound; the normal bound of P5; the Bonferroni bound of
  P8.
- Reported: for every K, placement and strategy the coverage and the mean of each bound, the mean
  paired difference from random rows with its standard error, the mean bound on the positives not
  yet found (the conservative bound less every positive a rater has seen), and how often the
  flagged units cost more than the budget. The text reports the direction of the difference for
  every sensitivity, whichever way it goes, and replaces the table and the statements of P5; it
  says that an earlier simulation used a screen that skips the published rows.

Known before: the results of P5, P7 and P8, and two trials on the band with other random numbers
(300 replicates per configuration of the conservative bound, positives placed anywhere; 60
replicates per configuration of the whole code). In both a screen of sensitivity 0.9 gave a lower
mean bound than random rows from about two to 50 positives, and in the second a higher one with
100, where the flagged units cost most of the budget.

### P15. The panel as a whole on the weak band (15 December 2026)

Not a registered analysis. Committed with this entry before it was run. Definitions:
`llr/weak_votes.py`; script `scripts/describe_weak_votes.py`, which writes
`results/weak_votes.json` and its manifest. The screen of the application is the union of the nine
panel models, while A2 gives the sensitivity of single models. P15 counts, for the lures of the
weak band in both references, how many have at least one vote of the panel at the label of record,
and the same for rows resolved as no lure. Counts only. Known before: A2 (single models label 1 to
6 of the 12 lures of the tie-breaker reference), and that the pair's reference has two lures there.

### P16. A union-intersection bound and 200 positives (15 December 2026)

Not a registered analysis. Committed with this entry before it was run. Definitions:
`llr/union_intersection.py`; script `scripts/posthoc_union.py`, which writes
`results/posthoc_union.json` and its manifest. The code of P14 is used unchanged.

- Reason: the Bonferroni bound of P8 and P14 is a weak comparator. Stratified election audits
  combine one P value per stratum by Fisher's method and maximise it over the split of the
  positives. The same test, inverted for the total, is valid for every placement.
- Design: the first 500 replicates of P14 for random rows and for the screen of sensitivity 0.9,
  both placements, and additionally K = 200 from the same generators. Reported per configuration:
  coverage and mean of the conservative bound, the search total, the Fisher bound and the
  Bonferroni bound, and in how many replicates the Fisher bound is below the conservative bound
  and below the search total.

Known before: the definition implies a larger bound than the exact one when no random row is a
positive (Proposition 4). A trial with 20 replicates per configuration gave Fisher means of about
380 to 530 for random rows, against 45 to 245 for the conservative bound (K up to 100), and no
replicate below the search total.

### Outcomes of P14 to P16 (15 December 2026)

Added after the runs; the entries above are unchanged.

- P14 (2,000 replicates in each of 64 configurations): the conservative bound covered K in at least
  96.1% and the search total in at least 95.8% of replicates. With 10 to 50 positives the screen of
  sensitivity 0.9 lowered the mean of the search total by 1.0 to 12.4 and that of the conservative
  bound by up to 36.3; the screen of sensitivity 0.5 changed the search total by -2.8 to 1.0; the
  one that finds nothing raised it by 1.6 to 3.9. With at most two positives, and with 100, the
  screen of sensitivity 0.9 raised the search total. The statement of P5 about screens is withdrawn
  from the text.
- P15: 8 of the 12 lures of the tie-breaker reference in the weak band have at least one vote of the
  panel, and both lures of the pair's reference; no published row resolved as no lure has one.
- P16: the Fisher bound covered in every replicate, was never below the conservative bound, and had
  a mean 1.6 to 8.4 times as large. With 200 positives the search total covered in 94.2% of the 500
  replicates of one configuration (standard error 1.0 points; it is at most the exact bound), the
  conservative bound in at least 98.6%.

### P17. The bound when the human rating misses lures (15 December 2026)

Not a registered analysis. Committed with this entry before it was run. Definitions:
`llr/missed_positives.py`; script `scripts/posthoc_missed.py`, which writes
`results/posthoc_missed.json` and its manifest.

- Reason: every bound of the paper takes the human label as the truth. The text says so as a
  limitation and gives no size for the effect.
- Definition: a rated lure is recognised with probability q, independently of the others and with
  the same q for every lure, and no other contract is recorded as a lure. The test of the paper is
  inverted with the distribution of the recorded count under this rating. Rated contracts that were
  not recorded may then be lures, in H as well as in the random rows.
- Reported, for q = 1, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3 and 0.2, on the strata of B3: the bound on
  the lures outside H, and the bound on all lures of the band with H as a stratum rated in full. At
  q = 1 both must equal the registered values, which the script checks.
- What it does not do: q is assumed and not estimated, and lures that every rater misses for the
  same reason are not covered by any q above zero.

Known before: the registered bounds (48 outside H, 50 in all), and a rough estimate that q = 0.5
doubles the bound outside H. The functions had been run on small invented strata only.

Change before the first result: the run started at commit `4cf1dc1` was stopped after eleven minutes
without writing anything, because the general case (H as a stratum rated in full) was too slow on 19
strata. States that cannot lead to a total above that of a split found by search are now dropped,
with tests that the result is the same without this step. The definitions are unchanged.

### P18. Smaller screens, and a screen without a language model (15 December 2026)

Not a registered analysis. Committed with this entry before it was run. Definitions:
`llr/smaller_screens.py`; script `scripts/posthoc_screens.py`, which writes
`results/posthoc_screens.json` and its manifest.

- Reason: the panel has nine models, and the paper gives no comparison with a smaller panel or with
  a simpler screen.
- Part A: for every non-empty subset of the nine models (511 subsets), the contracts it flags in
  the unflagged band, the lures among them by the tie-breaker reading, and the lures of the weak
  band with at least one vote, from the stored labels; summarised by subset size.
- Part B: a logistic regression on character n-grams of the name and the symbol, trained on the
  published rows alone. Its screen is as many contracts of the unflagged band as the panel flagged.
  One specification, at the library's defaults except for balanced classes and the number of
  iterations; no setting was compared with another.
- Limit: a contract that only the classifier flags has no human label, so what it finds is a lower
  limit. The two lures that the panel found decide part B almost alone.

Known before: the votes of every model on the 14 flagged contracts (P9), from which the counts of
single models follow: two models flagged both lures; and the lures of the weak band with a vote of
the whole panel (P15). The classifier had been run on invented texts only.

### P19. A screen and an audit on data where every unit has a human label (15 December 2026)

Not a registered analysis. The definitions below, the code that reads the data and sends the
requests (`llr/screening.py`, `scripts/run_screening.py`) and the digests of the data
(`config/screening_data.json`) are committed with this entry, before the first request. The code of
the analysis is committed before any answer is compared with a label.

- Reason: in the application most units have no human label, so the bound cannot be compared with
  the true number of missed lures, and a competing method cannot be judged.
- Data: literature screening. SYNERGY 1.0 (DOI 10.34894/HE6NAQ, CC0 1.0) gives for each of 26
  systematic reviews the title and abstract of every record and whether the review included it
  after reading the full text. Research questions and criteria come from the table of SYNERGY+ 4.0
  (DOI 10.34894/DDCVCV, CC0 1.0). The newer version was not used for the records because it
  withholds most abstracts.
- Choice of the reviews, by a rule on the table and the record counts: each record screened by two
  people, labels that match the publication, 4,000 to 10,000 records, fewer than 1% included. Four
  reviews meet it, and all four are used: `Bos_2018` (4,878 records, 10 included), `Leenaars_2019`
  (5,812, 17), `Wolters_2018` (4,280, 19) and `van_Dis_2020` (9,128, 72).
- Screens: `mistral-small3.2:24b` and `gpt-oss:20b`, each asked once per record (seed 1, other
  settings at the model's defaults) to include or exclude it from the review's title, question and
  criteria, with the instruction to include when a criterion is left open. H is the set of records
  answered "include" or without a valid answer. A third screen is the union of the two. For each
  screen a word-based one of the same size is formed: the records with the highest BM25 score
  against the title and the question of the review, with no setting tried against another.
- Audit with a screen: H is labelled in full, and n random records outside H are, n = 300, 600 and
  1,200. Audit without a screen: |H| + n random records. Both are stratified by the fifths of the
  BM25 rank over all records, with proportional allocation. The labels are those of the review,
  taken as the truth. 2,000 draws for each combination of review, screen and n.
- Bounds on the number of included records, one-sided at 95%: the conservative bound and the search
  total of the paper, and the stratified normal bound.
- Competing method: prediction-powered inference with the model's answers as predictions and
  |H| + n simple random labels, in three forms: the normal interval with coefficient 1, the same
  with the coefficient estimated from the sample, and a finite-sample form by betting for sampling
  without replacement. All three get the finite-population correction or its equivalent, and none
  is reported below the number of included records seen. The betting form uses 500 draws.
- Reported for each combination whatever the result: the size of H and the included records in it;
  the coverage and the mean of each bound; the mean of the paired difference between the audits with
  and without a screen; the mean number of included records seen; and the share of draws in which a
  bound falls below the truth.
- Limits: the four reviews are medical or psychological; they are published, so the models may have
  met their lists of included studies in training; the label rests on the full text and the screen
  on title and abstract; the human labels may contain errors of their own.

Known before: the sizes and the numbers of included records of all 26 reviews, how the included
records lie in the BM25 ranking (looked at for the choice of the version), and the time that three
models took on 24 records of a review that is not used here, whose answers were not compared with
its labels. No model had been run on the four reviews.

### Outcome of P18 (15 December 2026)

Added after the run; the entry above is unchanged.

- Part A: each single model flags between 1 and 10 contracts and at least one of the two lures that
  the panel found. Two models flag both alone: `gemma4:31b` with 4 contracts and `llama3.3:70b` with
  7. Of the 84 panels of three models, 49 flag both. Every panel of eight does.
- Part B: the classifier, trained on 402 rows of which 116 are lures, ranks the two lures at 1,308
  and 1,496 of 4,366 contracts, so neither is in its screen of 14. Two contracts of that screen were
  flagged by the panel as well, both labelled no lure, and the other 12 have no human label. The
  second round has no lure in the weak band by the tie-breaker reading, so that part says nothing
  about sensitivity there; the classifier passes 9 of the 73 rows.

### Change to P17 before its first result (16 December 2026)

The second run of P17 (code of commit `278fe84`) was stopped after about fifteen hours without
writing anything: for q well below 1 the general case is too slow on 19 strata even with the added
step. The bound on the lures outside H is computed exactly as defined. The bound on all lures of the
band, with H as a stratum rated in full, is now reported by two values that enclose it, as P6 did
for the registered bound: the total of an admissible split found by search, and a conservative total
that no admissible split exceeds. At q = 1 the first must equal the registered 50.

### Outcome of P17 (16 December 2026)

Added after the run; the entries above are unchanged. At q = 1 the registered values are returned (48
outside H, 50 in all). The bound on the lures outside H rises to 54, 70, 99 and 166 for q = 0.9,
0.7, 0.5 and 0.3. The bound on all lures of the band lies between 66 and 87, 106 and 139, 170 and
220, and 314 and 400 for the same values. The second rises faster because its test allows as many
recorded lures outside H as were recorded in all.

### Outcome of P19 (16 December 2026)

Added after the run; the entries above are unchanged. 48,196 requests, no error, no invalid answer.
A configuration is one review, one screen and one number of random rows.

- Screens (included records in H / size of H). `Bos_2018`, 10 included: `gpt-oss` 9/54, `mistral`
  8/122, union 9/145. `Leenaars_2019`, 17: 13/29, 15/95, 16/101. `Wolters_2018`, 19: 4/28, 12/49,
  12/69. `van_Dis_2020`, 72: 53/384, 28/363, 57/620. The word-based screens of the same sizes hold
  0 to 13, fewer than the model's in every case.
- Coverage. The conservative bound covered the truth in at least 95.2% of draws in every
  configuration, with or without a screen (95.15% before rounding). The search total covered it in at least 94.35% (standard
  error 0.5 points). The normal bound covered it in 5.4% to 90.9% with a model screen.
- Width at equal labels. The model screens lowered the mean of the search total in 2 of 12
  configurations with 300 random rows, 9 of 12 with 600 and 12 of 12 with 1,200; the change lay
  between a fall of 8.3 and a rise of 37.6. The word-based screens lowered it in none, none and 5
  of 12, two of these five by less than one standard error.
- Prediction-powered inference with the model screens. The normal interval with coefficient 1
  covered in at least 95.4% of draws and had a smaller mean than the search total in 10 of 36
  configurations, most of them with few random rows; it has no finite-sample guarantee. With the
  estimated coefficient it covered in 53.1% to 91.9%. The betting form covered in at least 96.8%
  and had a larger mean than the search total in all 36.
- A correction to the entry: it calls the difference between the audits with and without a screen
  paired. The draws of the two audits are independent; the mean difference is the same and its
  standard error is computed from the differences by draw index, which is valid.
- Added on reading the result: the counts of the third item are by the sign of the change. By more
  than two Monte Carlo standard errors the model screens lowered the mean of the search total in 2,
  9 and 11 of 12 configurations and the word-based ones in 0, 0 and 2. The paper gives these counts.

### P20. The textbook exact bound on the labelled reviews (16 December 2026)

Not a registered analysis. The definitions below and the code (`llr/simple_audit.py`,
`scripts/posthoc_simple_audit.py`) are committed before the run.

- Reason: the audits of P19 are stratified with proportional allocation, so every stratum has nearly
  the same sampling fraction. Stratification and the bound of the paper may then change little
  against a simple random sample with the one-sided hypergeometric bound, which needs no search and
  covers at the nominal level. The comparison with prediction-powered inference is also cleaner on
  simple random samples, which that method used in P19.
- Definition: H is labelled in full and n records are drawn by simple random sampling outside H. With
  x included records among them the bound is L_H plus the largest k for which
  P(Hypergeometric(M, k, n) <= x) exceeds 5%, M the records outside H. The audit without a screen
  draws |H| + n records from all. Reviews, screens, labels and n are those of P19.
- No simulation: the number of included records in the sample has a known hypergeometric law, since
  all labels are known, so the mean and the coverage of the bound are computed from it.
- Reported for each of the 72 audits with and 72 without a screen, whatever the result: mean,
  coverage, and the difference from the stored mean of the search total of P19; for the model
  screens also the difference of the stored means of the three forms of prediction-powered inference
  from the mean of this bound with the screen.

Known before: an ad hoc calculation had given means within 1.5 of the search total in all audits and
a coverage of at least 95.1%, and the betting form above the bound without a screen in 36 of 36.

### Outcome of P20 (16 December 2026)

Added after the run; the entry above is unchanged.

- The bound covered at least 95.1% in all 72 audits with and all 72 without a screen. Its mean lay
  within 2.3 of that of the search total (within 1.5 for the model screens and their counterparts).
- The model screens lowered its mean in 2, 10 and 12 of 12 configurations with 300, 600 and 1,200
  random records, by at most 8.7; the largest rise, 39.7, is on `van_Dis_2020` with 300. The
  word-based screens lowered it in 0, 0 and 5 of 12.
- The betting form had a larger mean than this bound with the screen in all 36 configurations, the
  normal form a smaller one in 10 and the tuned form a smaller one in 36.
- The paper reports this bound for the reviews, since it is the paper's bound for one stratum, is
  exact and needs no simulation, and states the stratified results of P19 beside it.
