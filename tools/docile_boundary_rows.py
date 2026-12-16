"""OCR date boundaries and a supervised same-line-item classifier for DocILE."""
from collections import Counter, defaultdict
from dataclasses import replace
from math import exp
import re

DATE = 'line_item_date'
DESCRIPTION = 'line_item_description'
DAY = re.compile(r'\d{1,2}/\d{1,2}/(?:\d{2}|\d{4})', re.ASCII)
WEEKDAY = re.compile(r'(?:Mo|Tu|We|Th|Fr|Sa|Su),', re.I)
FEATURES = ('bias', 'overlap_y', 'center_gap', 'top_gap', 'bottom_gap', 'vertical_gap',
            'height_ratio', 'overlap_x', 'x_gap', 'same_type', 'description', 'date', 'same_date')
SPLIT_MAX = .1
MERGE_MIN = .98
WINDOW = 12


def date_variants(fields, words_by_page, pcc):
    """Require exact coverage of the original OCR centers before splitting a stacked pair."""
    stacked, weekday, priced = [], [], []
    row_types = defaultdict(set)
    for f in fields:
        if not f.use_only_for_ap:
            row_types[f.page, f.line_item_id].add(f.fieldtype)
    edits = Counter()
    dates = [f for f in fields if f.fieldtype == DATE and not f.use_only_for_ap]
    points = {id(f): pcc.get_covered_pccs(f.bbox, f.page) for f in dates}
    for f in fields:
        stacked.append(f)
        weekday.append(f)
        priced.append(f)
        covered = points.get(id(f))
        if not covered or not f.text:
            continue
        lines = f.text.splitlines()
        if len(lines) not in (1, 2) or not all(DAY.fullmatch(s) for s in lines):
            continue
        others = [g for g in dates if g is not f and g.page == f.page]
        if any(covered & points[id(g)] for g in others):
            continue
        box = f.bbox
        words = words_by_page[f.page]
        if len(lines) == 2:
            pair = sorted((w for w in words if w.text in lines and
                           w.bbox.intersects(box) and pcc.get_covered_pccs(w.bbox, f.page) & covered),
                          key=lambda w: w.bbox.top)
            if [w.text for w in pair] != lines or pair[0].bbox.bottom > pair[1].bbox.top:
                continue
            a, b = (pcc.get_covered_pccs(w.bbox, f.page) for w in pair)
            if a and b and not a & b and a | b == covered:
                stacked[-1:] = [replace(f, bbox=w.bbox, text=w.text) for w in pair]
                edits['stacked'] += 1
                types = row_types[f.page, f.line_item_id]
                if (types & {'line_item_amount_gross', 'line_item_amount_net'}
                        and types & {'line_item_unit_price_gross', 'line_item_unit_price_net'}):
                    priced[-1:] = stacked[-2:]
                    edits['priced'] += 1
        else:
            prefixes = [w for w in words if WEEKDAY.fullmatch(w.text or '')
                        and 0 <= box.left - w.bbox.right <= box.height
                        and box.top <= w.bbox.centroid[1] <= box.bottom]
            if len(prefixes) != 1:
                continue
            prefix = prefixes[0]
            extra = pcc.get_covered_pccs(prefix.bbox, f.page)
            wider = box.union(prefix.bbox)
            if (extra and not any(extra & points[id(g)] for g in others)
                    and pcc.get_covered_pccs(wider, f.page) == covered | extra):
                weekday[-1] = replace(f, bbox=wider, text=prefix.text + ' ' + f.text)
                edits['weekday'] += 1
    return stacked, weekday, priced, edits


def features(a, b):
    """Symmetric geometry and field types. No row IDs, text, layout or document IDs."""
    x, y = a.bbox, b.bbox
    small = max(min(x.height, y.height), 1e-6)
    large = max(x.height, y.height, 1e-6)
    dy = min(x.bottom, y.bottom) - max(x.top, y.top)
    dx = min(x.right, y.right) - max(x.left, y.left)
    types = (a.fieldtype, b.fieldtype)
    return (1., max(0, dy) / small, min(6, abs(x.centroid[1] - y.centroid[1]) / small),
            min(6, abs(x.top - y.top) / small), min(6, abs(x.bottom - y.bottom) / small),
            min(6, max(0, -dy) / small), small / large, max(0, dx) / max(min(x.width, y.width), 1e-6),
            max(0, -dx), float(types[0] == types[1]), float(DESCRIPTION in types),
            float(DATE in types), float(types == (DATE, DATE)))


def pairs(fields):
    order = sorted(range(len(fields)), key=lambda i: (fields[i].page, fields[i].bbox.top, fields[i].bbox.left))
    for pos, i in enumerate(order):
        a = fields[i]
        for j in order[pos + 1:pos + 1 + WINDOW]:
            b = fields[j]
            if a.page != b.page or b.bbox.top - a.bbox.bottom > .06:
                break
            yield i, j


def fit(documents):
    """L2-regularized logistic regression using nearby fields in annotated fitting documents."""
    import numpy as np
    from scipy.optimize import minimize
    from scipy.special import expit

    blocks = []
    for fields in documents:
        rows = [(*features(fields[i], fields[j]), float(fields[i].line_item_id == fields[j].line_item_id))
                for i, j in pairs(fields)]
        if rows:
            blocks.append(np.asarray(rows))
    if not blocks:
        raise ValueError('No training pairs.')
    matrix = np.concatenate(blocks)
    x, y = matrix[:, :-1], matrix[:, -1]
    if y.min() == y.max():
        raise ValueError('Need both positive and negative pairs.')

    def objective(weights):
        z = np.einsum('ij,j->i', x, weights)
        loss = np.sum(np.logaddexp(0., z) - y * z) + .5 * (weights[1:] @ weights[1:])
        gradient = np.einsum('i,ij->j', expit(z) - y, x)
        gradient[1:] += weights[1:]
        return loss, gradient

    result = minimize(objective, np.zeros(x.shape[1]), method='L-BFGS-B', jac=True)
    if not result.success:
        raise ValueError(f'Pair fitting failed with {result.message}')
    return {'weights': result.x.tolist(), 'features': FEATURES, 'pairs': len(y),
            'positive_pairs': int(y.sum()), 'iterations': int(result.nit)}


def probability(a, b, weights):
    z = sum(v * w for v, w in zip(features(a, b), weights, strict=True))
    return 1 / (1 + exp(-max(-50., min(50., z))))


def regroup(fields, weights):
    """Split conflicting rows at a weak link, then join unambiguous complementary rows."""
    rows = defaultdict(list)
    for i, f in enumerate(fields):
        rows[f.line_item_id].append(i)
    next_id = max(rows, default=0) + 1
    edges = {(i, j): probability(fields[i], fields[j], weights) for i, j in pairs(fields)}
    changes = Counter()

    def types(indices):
        return {fields[k].fieldtype for k in indices}

    def single_page(indices):
        return len({fields[k].page for k in indices}) == 1

    for rid, indices in list(rows.items()):
        if len(indices) < 2 or not single_page(indices) or len(indices) > WINDOW:
            continue
        order = sorted(indices, key=lambda i: fields[i].bbox.top)
        cuts = []
        for k in range(1, len(order)):
            above, below = order[:k], order[k:]
            if max(fields[j].bbox.bottom for j in above) > fields[below[0]].bbox.top:
                continue
            common = types(above) & types(below)
            if not common - {DATE, DESCRIPTION} or DATE in common:
                continue
            # Missing edges cannot justify a split.
            score = max(edges.get((i, j), 1.) for i in above for j in below)
            if score <= SPLIT_MAX:
                cuts.append((above, below))
        if len(cuts) == 1:
            rows[rid], rows[next_id] = cuts[0]
            next_id += 1
            changes['split'] += 1

    assignment = {i: rid for rid, indices in rows.items() for i in indices}
    links = set()
    for (i, j), p in edges.items():
        a, b = assignment[i], assignment[j]
        if a == b or p < MERGE_MIN:
            continue
        if single_page(rows[a] + rows[b]) and not types(rows[a]) & types(rows[b]):
            links.add(tuple(sorted((a, b))))
    degree = Counter(rid for edge in links for rid in edge)
    for a, b in sorted(links):
        if degree[a] == degree[b] == 1:
            for i in rows[b]:
                assignment[i] = a
            changes['merge'] += 1
    return [replace(f, line_item_id=assignment[i]) if assignment[i] != f.line_item_id else f
            for i, f in enumerate(fields)], changes
