"""Take the cards of the local ignored list off the board, before the page is drawn or numbered.

apply(board, entries) returns a new board. Each entry is {"cid", "subject", "ignoredAt"} in the order the user ignored them. Its row
number is its place in that list, and it keeps that number even when the entry is not shown. A card whose cid is listed leaves its
section and goes under its row. An entry with no card on this board keeps its row with no cards.
When board["threadNewest"] (cid to newest received time) is later than ignoredAt, the thread comes back: its cards stay on the board,
get "New reply since ignored." at the start of why, and its row is not shown.
"""
import copy

KEYS = ('must', 'waitingYou', 'waiting', 'review')
NEW_REPLY = 'New reply since ignored.'


def _stamp(value):
    return str(value or '')[:19]


def apply(board, entries):
    out = copy.deepcopy(board)
    newest = board.get('threadNewest') if isinstance(board.get('threadNewest'), dict) else {}
    back = set()
    for e in entries:
        if isinstance(e, dict) and e.get('cid'):
            reply = _stamp(newest.get(e['cid']))
            if reply and reply > _stamp(e.get('ignoredAt')):
                back.add(e['cid'])
    rows, gone = [], {}
    for i, e in enumerate(entries):
        if not isinstance(e, dict) or e.get('cid') in back:
            continue
        rows.append({'n': i + 1, 'subject': e.get('subject') or '', 'cards': []})
        if e.get('cid'):
            gone[e['cid']] = len(rows) - 1
    for key in KEYS:
        keep = []
        for card in board.get(key, []):
            cid = card.get('cid') if isinstance(card, dict) else None
            if cid in back:
                card = dict(card)
                card['why'] = ' '.join(x for x in (NEW_REPLY, str(card.get('why') or '').strip()) if x)
                keep.append(card)
            elif cid in gone:
                rows[gone[cid]]['cards'].append({'section': key, 'card': card})
            else:
                keep.append(card)
        out[key] = keep
    out['ignored'] = rows
    out['hidden'] = sum(len(r['cards']) for r in rows)
    return out
