"""Take the cards of the local ignored list off the board, before the page is drawn or numbered.

apply(board, entries) returns a new board. Each entry is {"cid", "subject"} in the order the user ignored them; its row number is its
place in that list. A card whose cid is listed leaves its section and goes under its row. An entry with no card on this board keeps its
row with no cards, so the user still sees what is ignored.
"""
import copy

KEYS = ('must', 'waitingYou', 'waiting', 'review')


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
    out['ignored'] = rows
    out['hidden'] = sum(len(r['cards']) for r in rows)
    return out
