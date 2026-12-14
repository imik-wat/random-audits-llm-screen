"""Gate G1: can the published human-rated sample carry a study of surrogate labels?"""
from __future__ import annotations
from typing import Mapping
from . import estimators as est
from .release import BANDS, FLAGGED_BAND, Design, adjudicated, agreed, conjunction
SENSITIVITIES = (0.5, 0.75, 0.9, 1.0)
FALSE_POSITIVE_RATES = (0.0, 0.005, 0.01, 0.02, 0.05)
RECALL_TOLERANCE = 1e-12
UPPER_BOUND_CONFIDENCE = 0.95
UNFLAGGED_BAND = 'none'
Labels = Mapping[str, 'bool | None']

def reference_labels(design: Design, sheets: Mapping[str, Mapping[str, Mapping[str, str]]], roles: Mapping[str, object]) -> dict[str, dict[str, 'bool | None']]:
    first, second = roles['pair']
    third = roles['adjudicator']
    out: dict[str, dict[str, 'bool | None']] = {'agreed': {}, 'adjudicated': {}}
    for row_id in design.rows:
        a = conjunction(sheets[first][row_id])
        b = conjunction(sheets[second][row_id])
        c = conjunction(sheets[third][row_id])
        out['agreed'][row_id] = agreed(a, b)
        out['adjudicated'][row_id] = adjudicated(a, b, c)
    return out

def _by_stratum(design: Design, labels: Labels) -> dict[tuple[str, str], list[bool]]:
    grouped: dict[tuple[str, str], list[bool]] = {}
    for row_id, value in labels.items():
        if value is not None:
            grouped.setdefault(design.stratum_of(row_id), []).append(value)
    return grouped

def confusion(design: Design, labels: Labels) -> dict[str, object]:
    raw = {'TP': 0, 'FP': 0, 'FN': 0, 'TN': 0}
    strata = []
    for cell, values in sorted(_by_stratum(design, labels).items()):
        flagged = cell[1].startswith(FLAGGED_BAND)
        observations = [(flagged, value) for value in values]
        for _, positive in observations:
            raw[('TP' if positive else 'FP') if flagged else 'FN' if positive else 'TN'] += 1
        strata.append((design.population[cell], observations))
    cells = est.weighted_cells(strata)
    return {'labelled_rows': sum(raw.values()), 'sampled': raw, 'weighted': cells, 'recall': est.recall(cells)}

def reproduce(design: Design, references: Mapping[str, Labels], published: Mapping[str, object]) -> dict[str, object]:
    targets = {'agreed': published['primary']['P1_conjunction']['pooled'], 'adjudicated': published['adjudicated_reported_separately']['P1_conjunction']}
    report: dict[str, object] = {}
    for name, target in targets.items():
        ours = confusion(design, references[name])
        expected_recall = target['estimates']['recall']['point']
        same = ours['labelled_rows'] == target['agreed_rows'] and ours['sampled'] == {k: target['sampled_confusion'][k] for k in ours['sampled']} and (ours['recall'] is not None) and (abs(ours['recall'] - expected_recall) <= RECALL_TOLERANCE)
        if not same:
            raise ValueError(f"reproduction of the published {name} analysis failed: ours {ours['sampled']} recall {ours['recall']}, published {target['sampled_confusion']} recall {expected_recall}")
        report[name] = {'labelled_rows': ours['labelled_rows'], 'sampled': ours['sampled'], 'recall': ours['recall'], 'published_recall': expected_recall, 'matches_published': True}
    return report

def band_summary(design: Design, labels: Labels) -> dict[str, dict[str, object]]:
    grouped = _by_stratum(design, labels)
    drawn: dict[str, int] = {band: 0 for band in BANDS}
    for row in design.rows.values():
        drawn[row.band] += 1
    out: dict[str, dict[str, object]] = {}
    for band in BANDS:
        cells = [cell for cell in design.population if cell[1].startswith(band)]
        labelled_cells = [cell for cell in cells if cell in grouped]
        strata = [(design.population[cell], [int(v) for v in grouped[cell]]) for cell in labelled_cells]
        estimate = est.stratified_total(strata) if strata else None
        covered = sum((design.population[cell] for cell in labelled_cells))
        positives = sum((sum(grouped[cell]) for cell in labelled_cells))
        bound = est.zero_event_upper_bound([(design.population[cell], len(grouped[cell])) for cell in labelled_cells], UPPER_BOUND_CONFIDENCE) if labelled_cells and positives == 0 else None
        out[band] = {'exact_upper_bound_positive_contracts': bound, 'frame_contracts': sum((design.population[cell] for cell in cells)), 'strata': len(cells), 'strata_with_labelled_rows': len(labelled_cells), 'frame_contracts_in_labelled_strata': covered, 'sampled_rows': drawn[band], 'labelled_rows': sum((len(grouped[cell]) for cell in labelled_cells)), 'labelled_positive_rows': sum((sum(grouped[cell]) for cell in labelled_cells)), 'estimated_positive_contracts': estimate.total if estimate else None, 'plug_in_variance': estimate.variance if estimate else None, 'strata_variance_unestimable': estimate.unestimable if estimate else None, 'strata_partly_sampled_all_rows_alike': estimate.degenerate if estimate else None, 'estimated_prevalence': estimate.total / covered if estimate and covered else None}
    return out

def variance_shares(bands: Mapping[str, Mapping[str, object]]) -> dict[str, 'float | None']:
    parts = {band: block['plug_in_variance'] or 0.0 for band, block in bands.items()}
    total = sum(parts.values())
    return {band: value / total if total else None for band, value in parts.items()}

def surrogate_requirements(prevalence: 'float | None') -> 'dict[str, object] | None':
    if prevalence is None or not 0.0 < prevalence < 1.0:
        return None
    table = []
    for sensitivity in SENSITIVITIES:
        for rate in FALSE_POSITIVE_RATES:
            table.append({'sensitivity': sensitivity, 'false_positive_rate': rate, 'untuned_variance_ratio': est.untuned_variance_ratio(prevalence, sensitivity, rate), 'tuned_variance_ratio': est.tuned_variance_ratio(prevalence, sensitivity, rate)})
    return {'prevalence': prevalence, 'breakeven_false_positive_rate': {str(s): est.breakeven_false_positive_rate(prevalence, s) for s in SENSITIVITIES}, 'table': table}

def build_report(design: Design, sheets: Mapping[str, Mapping[str, Mapping[str, str]]], roles: Mapping[str, object], published: Mapping[str, object]) -> dict[str, object]:
    references = reference_labels(design, sheets, roles)
    report: dict[str, object] = {'reproduction': reproduce(design, references, published)}
    by_reference = {}
    for name, labels in references.items():
        bands = band_summary(design, labels)
        unresolved = sum((1 for value in labels.values() if value is None))
        cells = confusion(design, labels)['weighted']
        bound = bands[UNFLAGGED_BAND]['exact_upper_bound_positive_contracts']
        by_reference[name] = {'unresolved_rows': unresolved, 'recall_if_unflagged_band_at_upper_bound': cells['TP'] / (cells['TP'] + cells['FN'] + bound) if bound is not None else None, 'upper_bound_confidence': UPPER_BOUND_CONFIDENCE, 'bands': bands, 'variance_share_by_band': variance_shares(bands), 'surrogate_requirements_by_band': {band: surrogate_requirements(block['estimated_prevalence']) for band, block in bands.items()}}
    report['by_reference'] = by_reference
    report['frame'] = {'contracts': sum(design.population.values()), 'contracts_by_chain': {chain: sum((n for (c, _), n in design.population.items() if c == chain)) for chain in sorted({c for c, _ in design.population})}, 'sampled_rows': len(design.rows)}
    language = published['secondary']['language_gap']
    report['published_limits'] = {'rows_with_non_english_call_to_action_agreed_by_the_pair': language['rows_non_english_cta_both_raters'], 'kappa_of_the_primary_pair': {field: published['kappa'][field]['kappa'] for field in sorted(published['kappa'])}}
    return report
