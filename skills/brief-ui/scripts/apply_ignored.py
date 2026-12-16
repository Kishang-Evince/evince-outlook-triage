"""Take the cards of the local ignored list off the board, before the page is drawn or numbered.

apply(board, entries) returns a new board. Each entry is {"cid", "subject"} in the order the user ignored them; its row number is its
place in that list. A card whose cid is listed leaves its section and goes under its row. An entry with no card on this board keeps its
row with no cards, so the user still sees what is ignored.
"""
import copy
import hashlib

KEYS = ('must', 'waitingYou', 'waiting', 'review')
COMMIT_KINDS = ('mine', 'others')


def commit_key(row):
    """The ignore id of one promise: its conversation plus its text, so ignoring one promise leaves the others and the waiting card alone."""
    raw = f"{row.get('cid') or ''}|{row.get('what') or ''}".encode('utf-8')
    return 'cm:' + hashlib.sha1(raw).hexdigest()[:12]


def commit_rows(board):
    c = board.get('commitments') if isinstance(board.get('commitments'), dict) else {}
    return [(kind, r) for kind in COMMIT_KINDS for r in (c.get(kind) or []) if isinstance(r, dict)]


def apply(board, entries):
    out = copy.deepcopy(board)
    gone = {e.get('cid'): i for i, e in enumerate(entries) if isinstance(e, dict) and e.get('cid')}
    rows = [{'n': i + 1, 'subject': e.get('subject') or '', 'cards': []} for i, e in enumerate(entries) if isinstance(e, dict)]
    for key in KEYS:
        keep = []
        for card in board.get(key, []):
            i = gone.get(card.get('cid')) if isinstance(card, dict) else None
            if i is None:
                keep.append(card)
            else:
                rows[i]['cards'].append({'section': key, 'card': card})
        out[key] = keep
    gone_commit = {}
    for i, e in enumerate(entries):
        if isinstance(e, dict) and str(e.get('cid') or '').startswith('cm:'):
            gone_commit[e['cid']] = i
    if gone_commit and isinstance(board.get('commitments'), dict):
        out['commitments'] = {k: [] for k in COMMIT_KINDS}
        for kind in COMMIT_KINDS:
            for r in board['commitments'].get(kind) or []:
                i = gone_commit.get(commit_key(r)) if isinstance(r, dict) else None
                if i is None:
                    out['commitments'][kind].append(r)
                else:
                    rows[i]['cards'].append({'section': 'commit', 'card': r})
    out['ignored'] = rows
    out['hidden'] = sum(len(r['cards']) for r in rows)
    return out
