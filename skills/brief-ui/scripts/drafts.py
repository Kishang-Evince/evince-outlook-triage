"""Reply drafts on the chat board: find the saved drafts, put each on its card with the mail it answers, and take a re-written text.

The run lists the Drafts folder once after draft-writer (Step 8E). Glean saves that result with the other List messages files, so this
module reads it from disk and the model never copies a draft into board.json. A draft is matched to its card by conversationId, and a
follow-up draft (a new mail, so a new conversation) by subject and recipient.
"""
import glob
import html
import json
import os
import re

import components as co

SECTION_KEYS = ('must', 'waitingYou', 'waiting', 'review')
QUOTE_HTML = ('id="divRplyFwdMsg"', 'id="appendonsend"', '<hr')  # where Outlook starts the quoted original in a reply
ORIGINAL_MAX = 1500


def find_drafts(obj, out):
    if isinstance(obj, dict):
        if obj.get('isDraft') is True and co.has(obj.get('id')):
            out.append(obj)
        for v in obj.values():
            find_drafts(v, out)
    elif isinstance(obj, list):
        for v in obj:
            find_drafts(v, out)


def load_drafts(pattern):
    """Every saved draft, newest file last, one entry per id."""
    by_id = {}
    for path in sorted(glob.glob(pattern), key=lambda p: (os.path.getmtime(p), p)):
        try:
            with open(path, encoding='utf-8') as f:
                found = []
                find_drafts(json.load(f), found)
        except (OSError, ValueError):
            continue
        for d in found:
            by_id[d['id']] = d
    return list(by_id.values())


def body_of(m):
    b = m.get('body')
    if isinstance(b, dict):
        c = co.text(b.get('content')).replace('\r', '')
        return c, co.text(b.get('contentType')).lower() == 'html' or '<' in c
    if co.has(b):
        c = co.text(b).replace('\r', '')
        return c, '<' in c
    return co.text(m.get('bodyPreview')).replace('\r', ''), False


def html_text(value):
    t = re.sub(r'(?is)<(script|style)\b.*?</\1>', '', value)
    t = re.sub(r'(?i)<br\s*/?>|</p>|</div>|</li>|</tr>', '\n', t)
    t = html.unescape(re.sub(r'<[^>]+>', '', t)).replace('\xa0', ' ')
    t = '\n'.join(line.rstrip() for line in t.splitlines())
    return re.sub(r'\n{3,}', '\n\n', t).strip()


def reply_text(m):
    """The text the user wrote, above the quoted original."""
    raw, is_html = body_of(m)
    if is_html:
        cut = [raw.find(k) for k in QUOTE_HTML if raw.find(k) > 0]
        raw = html_text(raw[:min(cut)] if cut else raw)
    return re.split(r'\n_{8,}|\nFrom: .+\n(?:Sent|Date): ', raw)[0].strip()


def names(recipients):
    out = []
    for r in recipients if isinstance(recipients, list) else []:
        a = r.get('emailAddress') if isinstance(r, dict) else None
        if isinstance(a, dict):
            out.append(co.text(a.get('address') or a.get('name')))
    return ', '.join(x for x in out if x)


def stamp(m):
    return co.text(m.get('lastModifiedDateTime') or m.get('createdDateTime') or m.get('receivedDateTime') or m.get('sentDateTime'))


def norm_subject(value):
    return re.sub(r'^\s*((re|fw|fwd)\s*:\s*)+', '', co.text(value), flags=re.I).strip().lower()


def who(m):
    f = m.get('from') or m.get('sender')
    a = f.get('emailAddress') if isinstance(f, dict) else None
    return (co.text(a.get('name')).lower(), co.text(a.get('address')).lower()) if isinstance(a, dict) else ('', '')


def when_of(m):
    return co.text(m.get('receivedDateTime') or m.get('sentDateTime'))


def addresses(recipients):
    out = set()
    for r in recipients if isinstance(recipients, list) else []:
        a = r.get('emailAddress') if isinstance(r, dict) else None
        if isinstance(a, dict) and co.has(a.get('address')):
            out.add(co.text(a.get('address')).strip().lower())
    return out


def answered(key, card, msgs):
    """The mail a draft answers: for an inbound card the newest mail from the card's person, for a waiting card the newest sent request."""
    if not msgs:
        return None
    person = co.text(card.get('recipients') if key == 'waiting' else card.get('person')).lower()
    theirs = [m for m in msgs if any(x and x in person for x in who(m))]
    pick = ([m for m in msgs if m not in theirs] or msgs) if key == 'waiting' else (theirs or msgs)
    return max(pick, key=when_of)


def expected(key, card, m):
    """The exact addresses a draft for this card goes to: the sender and any Reply-To of the mail answered, or every recipient of the
    sent request for a waiting card."""
    if key == 'waiting':
        return addresses(m.get('toRecipients')) | addresses(m.get('ccRecipients')) if m else set()
    out = addresses(m.get('replyTo')) if m else set()
    sender = who(m)[1] if m else ''
    if sender:
        out.add(sender)
    if co.has(card.get('email')):
        out.add(co.text(card.get('email')).strip().lower())
    return out


def original_of(key, card, msgs):
    m = answered(key, card, msgs)
    if not m:
        return None
    raw, is_html = body_of(m)
    text = reply_text(m) if is_html else raw.strip()
    f = m.get('from') or m.get('sender')
    a = f.get('emailAddress') if isinstance(f, dict) else {}
    name = co.text(a.get('name') or a.get('address')) if isinstance(a, dict) else ''
    return {'from': 'You' if key == 'waiting' else name, 'when': when_of(m)[:10],
            'body': text[:ORIGINAL_MAX] + ('...' if len(text) > ORIGINAL_MAX else '')}


def match_all(data, drafts, mail):
    """Exact match of drafts to cards. Rule 1: the draft is in the card's conversation. Rule 2, for a draft written as a new mail: the same
    subject (Re: and Fw: ignored), a recipient that is exactly an address of the mail answered, and created after that mail. A draft that
    rule 2 gives to two cards goes to neither and is reported as ambiguous. Returns {card index: (draft, how)} and the ambiguous draft ids."""
    gone = set(data.get('goneDrafts') or [])  # drafts deleted in Outlook: the saved listing on disk still holds them
    drafts = [d for d in drafts if d['id'] not in gone]
    by_cid = {}
    for m in mail:
        by_cid.setdefault(co.text(m.get('conversationId')), []).append(m)
    cards = [(i, key, c) for i, (key, c) in enumerate((key, c) for key in SECTION_KEYS for c in data.get(key) or [] if isinstance(c, dict))]
    found, used = {}, set()
    for i, key, c in cards:
        cid = co.text(c.get('cid'))
        same = [d for d in drafts if cid and co.text(d.get('conversationId')) == cid]
        if same:
            d = max(same, key=stamp)
            found[i] = (d, 'conversation')
            used.update(x['id'] for x in same)
    claims = {}
    for i, key, c in cards:
        if i in found:
            continue
        m = answered(key, c, by_cid.get(co.text(c.get('cid')), []))
        to, subject, after = expected(key, c, m), norm_subject(c.get('subject')), when_of(m) if m else ''
        for d in drafts:
            if d['id'] in used or norm_subject(d.get('subject')) != subject or not (addresses(d.get('toRecipients')) & to):
                continue
            if after and stamp(d) and stamp(d) < after:
                continue
            claims.setdefault(d['id'], []).append((i, d))
    ambiguous = sorted(k for k, v in claims.items() if len({i for i, _ in v}) > 1)
    best = {}
    for k, v in claims.items():
        if k in ambiguous:
            continue
        i, d = v[0]
        if i not in best or stamp(d) > stamp(best[i]):
            best[i] = d
    for i, d in best.items():
        found[i] = (d, 'subject and address')
    return found, ambiguous, cards, by_cid


def attach(data, drafts, mail):
    """Put the matching draft and its original mail on every card. A draft re-written in this chat keeps its new text, because the saved
    list still holds the old one. Returns the number of cards with a draft."""
    found, _, cards, by_cid = match_all(data, drafts, mail)
    for i, key, card in cards:
        if i not in found:
            continue
        d = found[i][0]
        old = card.get('draft') if isinstance(card.get('draft'), dict) else {}
        kept = old.get('id') == d['id'] and old.get('state') == 'rewritten'
        card['draft'] = {'id': d['id'], 'state': 'rewritten' if kept else 'ready',
                         'body': old.get('body') if kept else reply_text(d), 'to': names(d.get('toRecipients')),
                         'link': co.https_link(d.get('webLink')) or old.get('link') or ''}
        orig = original_of(key, card, by_cid.get(co.text(card.get('cid')), []))
        if orig:
            card['originalMail'] = orig
    return len(found)


def existing(data, drafts, mail):
    """One row per board card: n, subject, hasDraft, draftId and how it matched, plus a final row with the ambiguous draft ids.
    Step 8E sends draft-writer only the cards with hasDraft false."""
    found, ambiguous, cards, _ = match_all(data, drafts, mail)
    rows = [{'n': i + 1, 'subject': co.text(c.get('subject')), 'hasDraft': i in found,
             'draftId': found[i][0]['id'] if i in found else '', 'how': found[i][1] if i in found else ''} for i, key, c in cards]
    return rows, ambiguous


def cards_by_number(data):
    out, n = {}, 0
    for key, _, _ in co.SECTIONS:
        for c in data.get(key) or []:
            n += 1
            out[n] = (key, c)
    return out


def show(data, ns):
    """What the agent needs to re-write cards ns: draft id, recipient, subject, current text, the original mail."""
    cards, rows = cards_by_number(data), []
    for n in ns:
        c = cards.get(n, (None, None))[1]
        d = c.get('draft') if isinstance(c, dict) and isinstance(c.get('draft'), dict) else None
        if not d or not co.has(d.get('id')):
            rows.append({'n': n, 'found': False})
            continue
        o = c.get('originalMail') if isinstance(c.get('originalMail'), dict) else {}
        rows.append({'n': n, 'found': True, 'draftId': d['id'], 'to': d.get('to'), 'subject': co.text(c.get('subject')),
                     'current': d.get('body'), 'original': o.get('body', ''), 'originalFrom': o.get('from', '')})
    return rows


def drop(data, ns):
    """The draft of card n is gone from Outlook. Take it off the card and remember its id, so the saved listing cannot put it back.
    Returns the numbers that had no draft."""
    cards, missing = cards_by_number(data), []
    for n in ns:
        c = cards.get(n, (None, None))[1]
        d = c.get('draft') if isinstance(c, dict) and isinstance(c.get('draft'), dict) else None
        if not d or not co.has(d.get('id')):
            missing.append(n)
            continue
        data.setdefault('goneDrafts', []).append(d['id'])
        del c['draft']
        c.pop('originalMail', None)
    return data, sorted(missing)


def apply_redo(data, texts):
    """texts maps a card number to its new draft text. The card keeps its draft id and shows Rewritten. Returns the numbers with no draft."""
    cards, missing = cards_by_number(data), []
    for k, text in texts.items():
        c = cards.get(int(k), (None, None))[1]
        d = c.get('draft') if isinstance(c, dict) else None
        if not isinstance(d, dict) or not co.has(d.get('id')) or not co.has(text):
            missing.append(int(k))
            continue
        d['body'], d['state'] = co.text(text).replace('\r', '').strip(), 'rewritten'
    return data, sorted(missing)
