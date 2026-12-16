#!/usr/bin/env python3
"""Completeness gate for the Outlook action board.

Usage: python3 board_gate.py
Run it after board.json is written and before the board is drawn. It takes the triage table of the saved List messages results
(the same I1, I2 ... and W1, W2 ... labels as triage.py) and checks that every row is accounted for:
a card in board.json (matched by cid), the category Brief: Ignored on the newest message, or a written reason for the label in classified.json
(a JSON object like {"I3": "newsletter, no ask"}). Prints "ok N of N rows accounted" and exits 0, or "missing M of N rows" with one line label|subject
per missing row and exits 1. Exits 2 when board.json is missing. It judges nothing, it only finds rows that nobody looked at.
Nothing is written or sent.
"""
import contextlib
import datetime
import io
import difflib
import glob
import hashlib
import re
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import triage as t  # noqa: E402

BOARD = os.path.join(t.WORKDIR, 'board.json')
CLASSIFIED = os.path.join(t.WORKDIR, 'classified.json')
SECTIONS = ('must', 'waitingYou', 'waiting', 'review')
IGNORED = 'Brief: Ignored'


def duplicate_cards(board):
    """[(cid, subjects)] of conversations that have more than one card across Sections 1 to 4. Step 9 allows one card per conversationId."""
    seen = {}
    for key in SECTIONS:
        for c in board.get(key) or []:
            if isinstance(c, dict) and c.get('cid'):
                seen.setdefault(str(c['cid']), []).append(str(c.get('subject') or ''))
    return [(cid, ' | '.join(subs)) for cid, subs in seen.items() if len(subs) > 1]


def responses_part(responses, part):
    """The people listed after "Replied:" or "Waiting:" in a card's Responses line. The list ends at a sentence end, a period
    inside an address (nobody.test@mail.example) is not one. none lists nobody."""
    m = re.search(part + r':\s*(.*?)(?:\.(?=\s|$)|$)', str(responses or ''), re.I)
    return [x.strip() for x in re.split(r',|\band\b', m.group(1) if m else '') if x.strip() and x.strip().lower() != 'none']


def ack_reply_gaps(result, board):
    """[(label, subject and note)] for Waiting on others cards whose Responses line lists as Replied someone whose only replies
    acknowledge or are automatic. Such a person is still waiting (Step 4B)."""
    cards = {str(c.get('cid')): c for c in board.get('waiting') or [] if isinstance(c, dict)}
    gaps = []
    for label, row in labelled(result):
        card = cards.get(row['cid']) if label.startswith('W') else None
        if not card:
            continue
        listed = {x.lower() for x in responses_part(card.get('responses'), 'replied')}
        names, real = row.get('names') or {}, {r['from'] for r in row.get('repliesAfter') or [] if not (r.get('ack') or r.get('auto'))}
        only_ack = [names.get(r['from'], r['from']) for r in row.get('repliesAfter') or [] if (r.get('ack') or r.get('auto')) and r['from'] not in real]
        wrong = [n for n in dict.fromkeys(only_ack) if n.lower() in listed]
        if wrong:
            gaps.append((label, f"{row['subject']} ({', '.join(wrong)} only acknowledged, list them under Waiting)"))
    return gaps


FULL_DATE = re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? \d{1,2},? \d{4}\b|\b\d{4}-\d{2}-\d{2}\b", re.I)


def card_name_gaps(result, board):
    """[(label, note)] for Waiting on others cards whose Responses line names someone in a spelling the card's recipients do not use."""
    cards = {str(c.get('cid')): c for c in board.get('waiting') or [] if isinstance(c, dict)}
    gaps = []
    for label, row in labelled(result):
        card = cards.get(row['cid']) if label.startswith('W') else None
        if not card:
            continue
        recipients = str(card.get('recipients') or '').lower()
        for part in ('replied', 'waiting'):
            for name in responses_part(card.get('responses'), part):
                if name.lower() not in recipients:
                    gaps.append((label, f"{row['subject']} ({name} is not named that way in the card recipients, use one spelling)"))
    return gaps


def promiser_gaps(result, board):
    """[(label, note)] for Others owe me rows that name someone other than the person who made the promise in that thread."""
    c = board.get('commitments') if isinstance(board, dict) else None
    others = [r for r in (c.get('others') or []) if isinstance(r, dict)] if isinstance(c, dict) else []
    gaps = []
    for label, row in labelled(result):
        addrs = row.get('promisers') or []
        if not label.startswith('I') or not addrs:
            continue
        names = row.get('names') or {}
        known = [names.get(a) or a for a in addrs]

        def fits(who):
            w = re.sub(r"\(.*?\)", '', str(who or '')).strip().lower()
            return any(w == str(names.get(a, '')).lower() or w == a or full_name_in(w, [a]) for a in addrs)
        for r in others:
            if str(r.get('cid')) == row['cid'] and not fits(r.get('who')):
                gaps.append((label, f"{row['subject']} (the promise was made by {', '.join(dict.fromkeys(known))}, not {r.get('who')})"))
    return gaps


# a promise that waits on something ("once the vendor confirms", "check with finance first") keeps No due date (tied to: ...)
TIED = re.compile(r"\b(once|after|when|until|unless|as soon as|first|depend(s|ing)? on|pending)\b", re.I)


def answers_dated_request(row):
    """True when a promise of this line has no date of its own, waits on nothing and answers your dated request, so it takes the
    request's date ("Yes, I will." to "send me the costs by Monday" is due Monday)."""
    promises = row.get('promises') or []
    return bool(row.get('requestDated')) and not any(t.has_date(p) for p in promises) and any(not TIED.search(p) for p in promises)


def promise_due_gaps(result, board):
    """[(label, note)] for Others owe me rows of an inbound line whose promises carry no date of their own while your request in
    the thread has one, yet the row says No due date. "Yes, I will." to "send me the costs by Monday" is due Monday."""
    c = board.get('commitments') if isinstance(board, dict) else None
    others = [r for r in (c.get('others') or []) if isinstance(r, dict)] if isinstance(c, dict) else []
    gaps = []
    for label, row in labelled(result):
        if not label.startswith('I') or not answers_dated_request(row):
            continue
        dues = [str(r.get('due') or '').strip() for r in others if str(r.get('cid')) == row['cid']]
        tied = any(TIED.search(p) for p in row['promises'])  # a tied promise may sit beside the plain yes, its row keeps its tie
        if any(due_kind(d) == 'none' or (d.lower().startswith('no due date') and not tied) for d in dues):
            gaps.append((label, f"{row['subject']} (the promise answers your request, which has a date, use that date as the due)"))
        elif any(not d.lower().startswith('no due date') and not FULL_DATE.search(d) for d in dues):
            gaps.append((label, f"{row['subject']} (write the due as a full date such as Dec 7, 2026 (Mon), not a weekday)"))
    return gaps


def same_person(a, b):
    """True when two addresses belong to one person by name (alice.morgan.test@mail.example and alice.morgan@corp.com)."""
    def parts(x):
        return {p for p in re.split(r'[._+-]', str(x).split('@')[0].lower()) if p.isalpha() and len(p) > 1 and p != 'test'}
    pa, pb = parts(a), parts(b)
    return a == b or (len(pa) >= 2 and len(pb) >= 2 and (pa <= pb or pb <= pa))


def waiting_name_gaps(result, board):
    """[(label, note)] for Waiting on others cards that do not name, under Waiting, a To recipient with no real reply (Step 2B:
    a reply from a Cc person never answers for a To recipient)."""
    cards = {str(c.get('cid')): c for c in board.get('waiting') or [] if isinstance(c, dict)}
    gaps = []
    for label, row in labelled(result):
        card = cards.get(row['cid']) if label.startswith('W') else None
        if not card:
            continue
        listed = responses_part(card.get('responses'), 'waiting')
        real = [r['from'] for r in row.get('repliesAfter') or [] if not (r.get('ack') or r.get('auto'))]
        names = row.get('names') or {}
        for addr in row.get('to') or []:
            if any(same_person(addr, f) for f in real):
                continue
            named = names.get(addr, '')
            if not any(x.lower() in (addr, named.lower()) or addr in x.lower() or full_name_in(x, [addr]) for x in listed):
                gaps.append((label, f"{row['subject']} (name {named or addr} under Waiting, no real reply from them yet)"))
    return gaps


def card_cids(board):
    """Conversation ids of every card in board.json, including the cards of items ignored in this chat."""
    cids = set()
    for key in SECTIONS:
        for c in board.get(key) or []:
            if isinstance(c, dict) and c.get('cid'):
                cids.add(str(c['cid']))
    for row in board.get('ignored') or []:
        for saved in (row.get('cards') or []) if isinstance(row, dict) else []:
            card = saved.get('card') if isinstance(saved, dict) else None
            if isinstance(card, dict) and card.get('cid'):
                cids.add(str(card['cid']))
    return cids


def unknown_cids(result, board):
    """[(where, note)] for cards and commitment rows whose cid is no row of the triage table. A mistyped hash would otherwise only show as a missing row."""
    known = {row['cid'] for _, row in labelled(result)}
    bad = [(key, c) for key in SECTIONS for c in board.get(key) or [] if isinstance(c, dict) and c.get('cid')]
    commits = board.get('commitments') if isinstance(board.get('commitments'), dict) else {}
    bad += [(key, r) for key in ('mine', 'others') for r in commits.get(key) or [] if isinstance(r, dict) and r.get('cid')]
    out = []
    for where, c in bad:
        cid = str(c['cid'])
        if cid not in known:
            near = difflib.get_close_matches(cid, known, n=1, cutoff=0.6)
            out.append((where, f"{cid} is not in the triage table" + (f', did you mean {near[0]}' if near else ', copy the cid from the triage table')))
    return out


def labelled(result):
    """[(label, row)] in the order of the triage table: I rows first, then W rows."""
    return ([(r.get('_label') or f'I{i}', r) for i, r in enumerate(result['conversations'], 1)] +
            [(r.get('_label') or f'W{i}', r) for i, r in enumerate(result['awaiting'], 1)])


MIN_REASON_CHARS = 15
MIN_REASON_WORDS = 3
MAX_SHARED_REASON = 3
WEAK = ' (reason too short or repeated)'
CODES = ('AUTO', 'ACK', 'INFO', 'DUP', 'REPLIED', 'LATER', 'KEPT', 'NOPROMISE', 'NOASK')
PROMISE_CODES = ('KEPT', 'NOPROMISE')
ANSWER_PROMISE_NOTE = (' (this promise answers your own request in the thread, so it is made to you and nobody has kept it yet: '
                       'give it a row in Others owe me with your request\'s date)')
KEPT_NOTE = (' (KEPT needs a later message from the person who promised, nobody wrote again after this promise, so it is still open: '
             'give it a row in Others owe me)')
# the script already drops negated and conditional ("if", "unless") promises, so a promise it counts that waits on a time or event
# ("once they are final", "after the review") is still a promise. NOPROMISE may not be justified by that wait.
WAIT_EXCUSE = re.compile(r"\b(condition(al|ed)?|once|until|after|depends|depending|pending|tied to|not (yet )?final|when ready|later)\b", re.I)
NOPROMISE_NOTE = (' (a promise that waits on a time or event is still a promise: give it a commitment row with the due '
                  'No due date (tied to: the words), NOPROMISE is for a line that promises nothing or promises someone else)')


def nopromise_ok(reason):
    return code_of(reason) != 'NOPROMISE' or not WAIT_EXCUSE.search(str(reason).partition(':')[2])
LATER_NOTE = ' (LATER is only for a board that hides sections on purpose: a FOCUS other than full board, or a SHOW_ setting of no. Set partial to true in board.json then)'
ASK_WORDS = {'request', 'requests', 'requested', 'ask', 'asks', 'asked', 'asking'}
NEGATORS = {'no', 'not', 'without', 'nothing', 'any', 'never'}
REQUEST_NOTE = ' (this reason names a request or an ask, so the row needs a card)'
CODE_NOTE = ' (start the reason with a code: ACK, INFO, DUP, REPLIED or LATER, then a colon)'
INBOUND_ASK_NOTE = ' (this mail asks you for something, it needs a card, or NOASK: <words> when nothing is really asked of you)'
SENT_ASK_NOTE = ' (this sent mail asks for something and has no real reply yet (an out of office or delivery failure is not one), it needs a Waiting on others card, or NOASK: <words> when nothing is really asked)'
CUT_NOTE = ' (the preview was cut off, read the full message with read_resource and save its text in bodies.json under this label, then run the gate again)'


def norm(reason):
    return ' '.join(str(reason or '').lower().split())


def weak_labels(classified):
    """Labels whose reason is too short (under 15 characters or 3 words) or is the same words as the reason of more than 3 rows."""
    counts = {}
    for reason in classified.values():
        if norm(reason):
            counts[norm(reason)] = counts.get(norm(reason), 0) + 1
    return {label for label, reason in classified.items() if norm(reason) and (
        len(norm(reason)) < MIN_REASON_CHARS or len(norm(reason).split()) < MIN_REASON_WORDS or counts[norm(reason)] > MAX_SHARED_REASON)}


def code_of(reason):
    head, sep, _ = str(reason or '').partition(':')
    return head.strip().upper() if sep else ''


def is_scoped(board):
    """True when the board leaves sections out on purpose (partial set to true in board.json)."""
    return board.get('partial') is True


def code_problem(row, reason, scoped=False):
    """A note when the code of the reason does not fit the facts of the row, else ''. ACK and INFO are the model's judgment, the rest is checkable."""
    code = code_of(reason)
    if code not in CODES:
        return CODE_NOTE
    if code == 'LATER' and not scoped:
        return LATER_NOTE
    if code == 'AUTO' and not row.get('auto'):
        return ' (AUTO needs an automated sender or an automatic reply, this row is human)'
    if code == 'DUP' and not row.get('sameSubjectAs'):
        return ' (DUP needs another conversation with the same subject, this row has none)'
    if code == 'DUP' and 'sameSenderAs' in row and not row['sameSenderAs']:
        return ' (DUP needs the same subject from the same sender, a different person asking is its own ask and needs a card)'
    if code == 'REPLIED' and not (row.get('sentAfter') or row.get('repliesAfter')):
        return ' (REPLIED needs a sent message after the newest mail, this row has none)'
    if code == 'REPLIED' and 'repliesAfter' in row and row.get('asks') and row['repliesAfter'] and all(r.get('ack') or r.get('auto') for r in row['repliesAfter']):
        return ' (the only replies acknowledge or are automatic (out of office, delivery failure), they do not close a request, give it a Waiting on others card)'
    if code in PROMISE_CODES and not row.get('promises'):
        return ' (KEPT and NOPROMISE are only for a line with promises, give this line a card or another code)'
    if code in ('ACK', 'INFO') and row.get('asks'):
        if 'from' in row:
            if row.get('direct', True) and not row.get('sentAfter'):
                return INBOUND_ASK_NOTE
        elif not row.get('repliesAfter') or all(r.get('ack') or r.get('auto') for r in row['repliesAfter']):
            return SENT_ASK_NOTE
    if code in ('INFO',) + PROMISE_CODES and row.get('previewCut') and not row.get('readFull'):
        return CUT_NOTE
    if not nopromise_ok(reason):
        return NOPROMISE_NOTE
    if code in ('ACK', 'INFO'):
        words = [w.strip('.,;!?').lower() for w in str(reason).partition(':')[2].split()]
        for i, w in enumerate(words):
            if w in ASK_WORDS and not NEGATORS.intersection(words[max(0, i - 2):i + 2]):
                return REQUEST_NOTE
    return ''


def missing(result, cids, classified, scoped=False, accounted=frozenset()):
    """[(label, subject)] of the rows that are no card, not ignored and have no usable written reason. A weak reason adds a note to the subject."""
    weak = weak_labels(classified)
    gaps = []
    for label, row in labelled(result):
        if row['cid'] in cids or label in accounted or IGNORED in row.get('categories', []) or row.get('auto'):
            continue
        if not norm(classified.get(label)):
            gaps.append((label, row['subject']))
        elif code_problem(row, classified[label], scoped):
            gaps.append((label, row['subject'] + code_problem(row, classified[label], scoped)))
        elif label in weak:
            gaps.append((label, row['subject'] + WEAK))
    return gaps


def automated_cards(result, cids):
    """[(label, subject)] of cards written for automated mail (no-reply sender, newsletter, automatic reply). Such rows are noise, never a card."""
    sent = {r['cid'] for r in result.get('awaiting') or []}  # an out of office or bounce in a sent request's thread: the card is the request
    return [(label, row['subject']) for label, row in labelled(result) if row.get('auto') and row['cid'] in cids and row['cid'] not in sent]


def commitment_counts(board):
    """{'mine': {cid: rows}, 'others': {cid: rows}}, how many commitment rows board.json holds for each thread."""
    counts = {'mine': {}, 'others': {}}
    c = board.get('commitments') if isinstance(board, dict) else None
    for kind in counts:
        for r in (c.get(kind) or []) if isinstance(c, dict) else []:
            if isinstance(r, dict) and r.get('cid'):
                counts[kind][str(r['cid'])] = counts[kind].get(str(r['cid']), 0) + 1
    return counts


def promise_summary(result, classified):
    """Short list of the inbound lines that hold promises and what happened to each (its reason code, or row when it has none)."""
    items = [f"{label} {code_of(classified.get(label)) or 'row'}" for label, row in labelled(result)
             if label.startswith('I') and row.get('promises')]
    return ('promises ' + ', '.join(items)) if items else 'promises none'


def commitment_gaps(result, board, classified):
    """[(label, subject and note)] for every promise the triage found that has no commitment row of its own, and every commitment row
    that names the user as the other person. A sent row is checked against Mine, an inbound row against Others owe me.
    A KEPT reason for the label (kept or withdrawn later in the thread) clears it."""
    counts, gaps = commitment_counts(board), []
    for label, row in labelled(result):
        n = len(row.get('promises') or [])
        reason = classified.get(label)
        if n and code_of(reason) == 'NOPROMISE' and not nopromise_ok(reason):
            # a carded line is not checked by missing(), so a weak NOPROMISE on it is caught here
            gaps.append((label, f"{row['subject']}{NOPROMISE_NOTE}"))
            continue
        if n and code_of(reason) == 'NOPROMISE' and label.startswith('I') and row.get('openPromises') and row.get('answersRequest'):
            gaps.append((label, f"{row['subject']}{ANSWER_PROMISE_NOTE}"))
            continue
        if n and code_of(reason) == 'KEPT' and label.startswith('I') and row.get('openPromises'):
            # KEPT means kept or withdrawn later in the thread, the person who promised must have written again
            gaps.append((label, f"{row['subject']}{KEPT_NOTE}"))
            continue
        if not n or row.get('auto') or IGNORED in (row.get('categories') or []) or code_of(reason) in PROMISE_CODES:
            continue
        have = counts['mine' if label.startswith('W') else 'others'].get(row['cid'], 0)
        if have == n:
            continue
        promised = f"{n} promise{'s' if n != 1 else ''}"
        rows = f"{have} commitment row{'s' if have != 1 else ''}"
        note = (f'{promised}, no commitment row with this cid' if not have else
                f'{promised}, {rows}, write one row per promise' if have < n else
                f'{promised}, {rows}, write exactly one row per promise')
        gaps.append((label, f"{row['subject']} ({note})"))
    me = str(result.get('me_name') or '').strip().lower()
    c = board.get('commitments') if isinstance(board, dict) else None
    if isinstance(c, dict):
        labels = {row['cid']: label for label, row in labelled(result)}
        for kind in ('mine', 'others'):
            for r in c.get(kind) or []:
                who = str(r.get('who') or '').strip() if isinstance(r, dict) else ''
                where = labels.get(str(r.get('cid')), 'commitment') if isinstance(r, dict) else 'commitment'
                if me and who.lower() == me:
                    gaps.append((where, f"{r.get('what') or ''} (who is the user, name the other person)"))
                elif '@' in who:
                    gaps.append((where, f"{r.get('what') or ''} (who is an email address, write the person's name)"))
    return gaps


def promise_cids(result, board):
    """The threads whose promises are on commitment rows: a sent line with promises on Mine, an inbound line with promises on Others owe me."""
    counts, out = commitment_counts(board), set()
    for label, row in labelled(result):
        if row.get('promises') and row['cid'] in counts['mine' if label.startswith('W') else 'others']:
            out.add(row['cid'])
    return out


def address_name_gaps(board):
    """[('card', subject and note)] for every card whose person (or recipients, for a sent request) is an email address, not a name."""
    gaps = []
    for key, who in (('must', 'person'), ('waitingYou', 'person'), ('review', 'person'), ('waiting', 'recipients')):
        for c in (board.get(key) or []) if isinstance(board, dict) else []:
            if isinstance(c, dict) and '@' in str(c.get(who) or ''):
                gaps.append(('card', f"{c.get('subject') or ''} (the name is an email address, write the person's name)"))
    return gaps


def responses_gaps(board):
    """[('card', subject and note)] for every Waiting on others card without its Responses line (who replied, who is still waiting)."""
    return [('card', f"{c.get('subject') or ''} (no responses, write who replied and who is still waiting)")
            for c in (board.get('waiting') or []) if isinstance(c, dict) and not str(c.get('responses') or '').strip()] if isinstance(board, dict) else []


MONTHS = {m: i for i, m in enumerate(('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'), 1)}


def day_of(value):
    """The first "Dec 4, 2026" style date in a text as a date, None when there is none."""
    m = re.search(r'\b([A-Z][a-z]{2}) (\d{1,2}), (\d{4})', str(value or ''))
    try:
        return datetime.date(int(m.group(3)), MONTHS[m.group(1)], int(m.group(2))) if m and m.group(1) in MONTHS else None
    except ValueError:
        return None


def due_now_gaps(board):
    """[('card', subject and note)] for every Waiting on your response card that is due today or overdue. It belongs in
    Must do today. A board without asOf is not checked."""
    if not isinstance(board, dict) or day_of(board.get('asOf')) is None:
        return []
    today, gaps = day_of(board.get('asOf')), []
    for c in board.get('waitingYou') or []:
        if not isinstance(c, dict):
            continue
        due = str(c.get('due') or '')
        day = day_of(due)
        if re.search(r'passed\s*\Z', due) or (day is not None and day <= today):
            gaps.append(('card', f"{c.get('subject') or ''} (due today or overdue, move this card from waitingYou to must)"))
    return gaps


def due_kind(due):
    """date when the due names a real date, none when it is plainly No due date, '' for anything else (tied to, urgent, Meeting not found)."""
    due = str(due or '').strip()
    if day_of(due) is not None:
        return 'date'
    return 'none' if due.rstrip('.').strip().lower() in ('no due date', 'not given', '') else ''


def due_gaps(result, board):
    """[(label, subject and note)] where a due date is not backed by the mail: a card or commitment row with a real date whose mail (or
    promise sentence) names no date, and a plain No due date where the mail names one. A cut preview without its saved full text is
    checked only for the second case, the date may sit past the cut."""
    if not isinstance(board, dict):
        return []
    gaps, rows = [], {}
    for label, row in labelled(result):
        rows.setdefault(row['cid'], (label, row))
    for key in ('must', 'waitingYou', 'review'):
        for c in board.get(key) or []:
            if not isinstance(c, dict) or str(c.get('cid')) not in rows:
                continue
            label, row = rows[str(c['cid'])]
            if 'dated' not in row:
                continue
            kind, whole = due_kind(c.get('due')), not row.get('previewCut') or row.get('readFull')
            # a date taken from a matched meeting ("before the budget sync") is backed by the calendar, meeting_due_gaps checks it
            if kind == 'date' and not row['dated'] and whole and not row.get('meetPhrases'):
                gaps.append((label, f"{c.get('subject') or ''} (due {c.get('due')} but the mail names no date, write No due date)"))
            elif kind == 'none' and row['dated']:
                gaps.append((label, f"{c.get('subject') or ''} (the mail names a due date or time, resolve it to a date or write No due date (tied to: the words))"))
    commits = board.get('commitments') if isinstance(board.get('commitments'), dict) else {}
    for kind_key in ('mine', 'others'):
        for r in commits.get(kind_key) or []:
            if not isinstance(r, dict) or str(r.get('cid')) not in rows:
                continue
            label, row = rows[str(r['cid'])]
            promises = row.get('promises') or []
            if not promises:
                continue
            dated = [t.has_date(p) for p in promises]
            kind = due_kind(r.get('due'))
            # an undated "Yes, I will." to your dated request takes the request's date, promise_due_gaps asks for it
            if kind == 'date' and not any(dated) and not (kind_key == 'others' and answers_dated_request(row)):
                gaps.append((label, f"{r.get('what') or ''} (due {r.get('due')} but the promise names no date, write No due date)"))
            elif kind == 'none' and all(dated):
                gaps.append((label, f"{r.get('what') or ''} (the promise names a due date, resolve it to a date)"))
    return gaps


def meeting_due_gaps(result, board, events):
    """[(label, subject and note)] for a card whose mail ties its deadline to a meeting ("before the client call") when the due does not
    follow the calendar: one matching meeting needs its start date as the due, several need "Several meetings match", none needs
    "Meeting not found". Without saved calendar results nothing is checked, and a "Calendar off" due always passes."""
    if not events or not isinstance(board, dict):
        return []
    rows = {}
    for label, row in labelled(result):
        rows.setdefault(row['cid'], (label, row))
    gaps = []
    for key in ('must', 'waitingYou', 'review'):
        for c in board.get(key) or []:
            if not isinstance(c, dict) or str(c.get('cid')) not in rows:
                continue
            label, row = rows[str(c['cid'])]
            phrases = row.get('meetPhrases') or []
            due = str(c.get('due') or '')
            if not phrases or 'calendar off' in due.lower():
                continue
            hits = t.match_meetings(phrases[0], events)
            if not hits and phrases[0] in (row.get('meetWeak') or []):
                continue  # "for the budget review" names a purpose unless the calendar has that meeting
            starts = sorted({e['start'] for e in hits})
            subject = c.get('subject') or ''
            if len(starts) == 1:
                day = datetime.date.fromisoformat(starts[0][:10])
                if day_of(due) != day:
                    gaps.append((label, f"{subject} (the mail ties it to the {phrases[0]}, the calendar has {hits[0]['title']} on "
                                        f"{day.strftime('%b')} {day.day}, {day.year} at {starts[0][11:]}, use its start as the due)"))
            elif len(starts) > 1:
                if 'several meetings match' not in due.lower():
                    names = ', '.join(sorted({e['title'] for e in hits}))
                    gaps.append((label, f"{subject} (the {phrases[0]} matches several meetings ({names}), write Several meetings match)"))
            elif 'meeting not found' not in due.lower():
                gaps.append((label, f"{subject} (no calendar meeting matches the {phrases[0]}, write Meeting not found)"))
    return gaps


MEETING_MARKS = ('Alert:', 'On the board:', 'Your promise:')


def first_name_in(name, addresses):
    """True when the first name of a person is one part of one of the addresses (dana in dana.whitfield.test@mail.example)."""
    first = (re.findall(r"[a-z]+", str(name or '').lower()) or [''])[0]
    return bool(first) and any(first in re.split(r'[._@+-]', a) for a in addresses)


def full_name_in(name, addresses):
    """True when every part of a person's name (two parts or more, titles in brackets left out) is a part of one attendee address,
    as dana and whitfield in dana.whitfield.test@mail.example. A first name alone never links."""
    parts = re.findall(r"[a-z]+", re.sub(r"\(.*?\)", '', str(name or '')).lower())
    return len(parts) >= 2 and any(all(p in re.split(r'[._@+-]', a) for p in parts) for a in addresses)


def related_cards(board, event, addresses=None):
    """Cards linked to a meeting, the best first: a card whose subject shares a word with the meeting title (not a generic meeting
    word) comes before a card whose mail came from or went to an attendee address, or whose person's full name is in an attendee address."""
    key = {w for w in t.words(event['title']) if w not in t.GENERIC_TITLE_WORDS}
    titled, people = [], []
    for section, who in (('must', 'person'), ('waitingYou', 'person'), ('review', 'person'), ('waiting', 'recipients')):
        for c in board.get(section) or []:
            if not isinstance(c, dict):
                continue
            names = [n for n in re.split(r',| and ', str(c.get(who) or '')) if n.strip()]
            if key & set(t.words(c.get('subject'))):
                titled.append(c)
            elif (addresses or {}).get(str(c.get('cid')), set()) & set(event['attendees']) or any(full_name_in(n, event['attendees']) for n in names):
                people.append(c)
    return titled + people


# the sub-agent sometimes sends its working notes with the entry, they are no part of the briefing
NARRATION = re.compile(r"\bI['\u2019]m\b|\bI['\u2019]ll\b|\bI['\u2019]ve\b|\bI am\b|\bI will\b|\bI have the\b|\bI found\b|\bI read\b|\bI opened\b|"
                       r"^(retrying|checking |reading |looking |let me |the profile is |the mail scan found|the mailbox (has|shows)|the meeting has no attendees|a direct attendee thread was found|"
                       r"no decisions, alerts)", re.I)
WORKING = re.compile(r"\bI['\u2019]m (completing|reading|checking|fetching|looking|searching|opening|exhausting|continuing|paging|selecting|scanning|retrying|retrieving|loading|reviewing|verifying|gathering|pulling|matching|now)\b|\b(pagination|continuation (page|token)|next page token)\b|^(the (mailbox|inbox) (search|has)|after excluding)", re.I)
CITE = re.compile(r"<cite>.*?</cite>|</?cite>", re.I)


def prep_line(x):
    """One line of a meeting prep entry without citation tags, or '' when it is a gate line we redraw or the sub-agent's working note."""
    x = ' '.join(CITE.sub('', str(x)).split())
    core = x.lstrip('-\u2022* ').strip()
    if not core or x.startswith(MEETING_MARKS) or NARRATION.match(core) or WORKING.search(core):
        return ''
    return x


TIME_LINE = re.compile(r"^(?:[A-Za-z]+ \d{1,2},?(?: \d{4})?,?\s*)?\d{1,2}(?::\d{2})?\s*(?:[AP]M)?\s*(?:to|-)\s*\d{1,2}(?::\d{2})?\s*(?:[AP]M)?$|"
                       r"^[A-Za-z]+ \d{1,2},? \d{4}$|^all day$", re.I)


# the sub-agent marks a VIP meeting with a prefix, "VIP: title" or "VIP | title | date"
VIP_PREFIX = r"^vip\s*[:|]\s*"


def entry_event(lines, events):
    """(index of the heading line, event) for the first line that starts with an event title, longest title first."""
    for n, line in enumerate(lines):
        low = re.sub(VIP_PREFIX, '', re.sub(r"\s*\((vip)\)", '', line.strip(), flags=re.I), flags=re.I).lower()
        for e in sorted(events, key=lambda e: -len(e['title'])):
            title = e['title'].strip().lower()
            rest = low[len(title):]
            if low.startswith(title) and (rest == '' or rest.lstrip().startswith(('|', ','))):
                return n, e
    return None, None


def drop_invite_links(body, ev, events):
    """Remove Low confidence links to another meeting's invite ("Low confidence, Client call: Teams invite sent"), with the status line
    that follows such a link. They are recency matches, not prep material."""
    others = [o['title'].lower() for o in events if o is not ev]
    out, skip = [], False
    for x in body:
        low = x.lower()
        if 'low' in low and 'confidence' in low and any(t in low for t in others):
            skip = not any(t in low and ':' in low.split(t, 1)[1] for t in others)  # header alone, its status is on the next line
            continue
        if skip and ('invite' in low or 'no decisions' in low):
            skip = False
            continue
        skip = False
        out.append(x)
    return out


LINK_HEAD = re.compile(r"^(high|medium|low)\b|\b(high|medium|low) confidence\b|\|\s*(high|medium|low)\b", re.I)


def own_invite(block, title):
    """True when a link carries the meeting's own title and its status only says the meeting is scheduled or has Teams details."""
    head = LINK_HEAD.sub('', block[0]).strip(' :|-').lower()
    return bool(title) and head == title.strip().lower() and bool(re.search(r"\b(scheduled|teams (meeting )?details|meeting details)\b", ' '.join(block[1:]), re.I))


def drop_weak_links(body, title=''):
    """Remove the linked threads that are no prep material, each with its status lines: a Low confidence link (recency only), a
    link to a cancellation notice and the meeting's own invite."""
    blocks, loose = [], []
    for x in body:
        if LINK_HEAD.search(x):
            blocks.append([x])
        elif x.lower().startswith('link:') or not blocks:
            loose.append((len(blocks), x))
        else:
            blocks[-1].append(x)
    keep = [b for b in blocks if not (re.search(r"\blow\b", LINK_HEAD.search(b[0]).group(0), re.I)
                                      or re.search(r"\bcancel(l?ed|lation)\b", ' '.join(b), re.I)
                                      or re.search(r"\binvit(e|ation)\b", b[0], re.I)
                                      or re.search(r"\binvit(e|ation)\b[^.]*\bsent\b", ' '.join(b), re.I)
                                      or own_invite(b, title))]
    lead = [x for at, x in loose if at == 0 and not x.lower().startswith('link:')]
    if any(re.search(r"\binvit(e|ation)\b[^.]*\bsent\b", x, re.I) for x in lead):
        lead = []  # the sub-agent described the meeting's own invite without a title line
    return lead + [x for b in keep for x in b] + \
           [x for at, x in loose if at > 0 or x.lower().startswith('link:')]


def heading(e, vip):
    day = datetime.date.fromisoformat(e['start'][:10])
    stamp = 'all day' if e['allDay'] else f"{e['start'][11:]} to {e['end'][11:]}"
    return f"{e['title']}{' (VIP)' if vip else ''}, {day.strftime('%b')} {day.day} {stamp}"


def meeting_lines(board, events, addresses=None):
    """Clean each Meeting prep entry (blank lines and the sub-agent's working notes out), rebuild its heading from the calendar
    (title, then date and time, so the card shows the title) and add the lines the calendar and the board can prove: Alert lines
    (overlaps, back to back, nothing to prep), On the board lines (related cards) and Your promise lines (Mine rows promised to an
    attendee). Lines added earlier are replaced, so the gate can run again. Unsummarized meetings get the same heading."""
    m = board.get('meetings') if isinstance(board, dict) else None
    if not isinstance(m, dict):
        return
    commits = (board.get('commitments') or {}) if isinstance(board.get('commitments'), dict) else {}
    for key in ('entries', 'unsummarized'):
        entries = m.get(key)
        if not isinstance(entries, list):
            continue
        for i, entry in enumerate(entries):
            lines = [y for y in (prep_line(x) for x in str(entry).split('\n')) if y]
            n, ev = entry_event(lines, events) if events else (None, None)
            if ev is None:
                entries[i] = '\n'.join(lines)
                continue
            vip = '(vip)' in lines[n].lower() or bool(re.match(VIP_PREFIX, lines[n].strip(), re.I))
            body = [x for k, x in enumerate(lines) if k != n and not TIME_LINE.match(x)]
            body = drop_weak_links(drop_invite_links(body, ev, events), ev['title'])
            if key == 'unsummarized':
                entries[i] = '\n'.join([heading(ev, vip)] + [f"Alert: overlaps {o['title']} ({o['start'][11:]} to {o['end'][11:]})" for o in t.clashes(ev, events)])
                continue
            cards = related_cards(board, ev, addresses)
            promises = [r for r in commits.get('mine') or [] if isinstance(r, dict) and full_name_in(r.get('who'), ev['attendees'])]
            add = [f"Alert: overlaps {o['title']} ({o['start'][11:]} to {o['end'][11:]})" for o in t.clashes(ev, events)]
            add += [f"Alert: back to back with {o['title']}" for o in t.back_to_back(ev, events) if o not in t.clashes(ev, events)]
            add += [f"On the board: {c.get('subject') or ''} ({c.get('person') or c.get('recipients') or ''}), due {c.get('due') or 'No due date'}"
                    for c in cards[:3]]
            add += [f"Your promise: {r.get('what') or ''}, due {r.get('due') or 'No due date'}" for r in promises[:2]]
            weak = [x for x in body if re.match(r'(high|medium|low)\b', x, re.I) or re.search(r', (high|medium|low) confidence', x, re.I)]
            if not cards and not promises and (not weak or all(x.lower().startswith('low') or ', low confidence' in x.lower() for x in weak)) and not ev['allDay']:
                add.append('Alert: nothing to prep, ' + ('only weak matches' if weak else 'no related mail or open item'))
            links = [x for x in body if x.lower().startswith('link:')]
            body = [x for x in body if not x.lower().startswith('link:')]
            entries[i] = '\n'.join([heading(ev, vip)] + body + add + links)


def promise_labels(result, board):
    """The sent lines (W labels) whose promise is on a Mine row. They need no other reason. An inbound line in the same thread still
    needs a card or a reason, because a thread can hold an ask as well as a promise."""
    counts = commitment_counts(board)
    return {label for label, row in labelled(result) if label.startswith('W') and row.get('promises') and row['cid'] in counts['mine']}


ROW_LABEL = re.compile(r"\b[IW]\d{1,3}\b")


def excluded(result, cids, classified, commit_cids=frozenset()):
    """The rows that have no card, for the list "Left out of this brief": subject, sender (the recipients for a sent row), a code, the reason and the Outlook link.
    The reason is the written one from classified.json without its code. Ignored mail and automated mail need no written reason."""
    out = []
    for label, row in labelled(result):
        if row['cid'] in cids:
            continue
        if IGNORED in (row.get('categories') or []):
            code, reason = 'IGNORED', 'Ignored earlier'
        elif row.get('auto'):
            code, reason = 'AUTO', 'Automated mail'
        elif label.startswith('W') and row['cid'] in commit_cids and row.get('promises'):
            # only a sent line is listed as In Commitments, an inbound line keeps its own reason so a missed ask stays visible
            code, reason = 'COMMIT', 'Tracked under Commitments'
        else:
            raw = str(classified.get(label) or '').strip()
            code = code_of(raw) or ''
            reason = raw.split(':', 1)[1].strip() if ':' in raw else (raw or 'Left out')
            reason = ' '.join(ROW_LABEL.sub('', reason).split()) or 'Left out'  # the table's row labels mean nothing to a reader
        who = row.get('from') if 'from' in row else ', '.join(row.get('to') or [])
        out.append({'subject': row['subject'], 'from': who or '', 'code': code, 'reason': reason, 'link': row.get('link') or ''})
    return out


def write_excluded(path, board, rows):
    board['excluded'] = rows
    with open(path, 'w', encoding='utf-8', newline='') as fh:
        json.dump(board, fh, ensure_ascii=False)


def load_json(path):
    try:
        with open(path, encoding='utf-8') as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def check(skip=None, seen=None):
    """Run every check and print the verdict. skip holds the cids the last chance pass left out: their rows, cards and commitment rows
    are taken out before checking and listed under Left out of this brief. seen receives the triage result and board for main."""
    board = load_json(os.environ.get('BOARD_GATE_BOARD', BOARD))
    if board is None:
        print('no board.json found, write the board first')
        return 2
    pattern = os.environ.get('TRIAGE_MAIL_GLOB', t.MAIL_GLOB)
    if not glob.glob(pattern):
        print('ok no saved mail')
        return 0
    result = t.triage(t.load_mail(pattern), bodies=t.load_bodies(os.environ.get('TRIAGE_BODIES', t.BODIES)))
    # rows an earlier last chance pass left out stay out, so a later check (the brief layout runs one) gives the same verdict
    kept = board.get('gateLeftOut') if isinstance(board.get('gateLeftOut'), dict) else {}
    skip = {**(kept.get('rows') or {} if kept.get('key') == run_key() else {}), **(skip or {})}
    left = [] if skip else None
    if skip:
        for label, row in labelled(result):
            row['_label'] = label  # rows left out must not renumber the rest, classified.json uses these labels
        left = [(row, skip[row['cid']]) for _, row in labelled(result) if row['cid'] in skip]
        for key in ('conversations', 'awaiting'):
            result[key] = [r for r in result[key] if r['cid'] not in skip]
        for key in SECTIONS:
            board[key] = [c for c in board.get(key) or [] if not (isinstance(c, dict) and str(c.get('cid')) in skip)]
        if isinstance(board.get('commitments'), dict):
            for key in ('mine', 'others'):
                board['commitments'][key] = [r for r in board['commitments'].get(key) or [] if not (isinstance(r, dict) and str(r.get('cid')) in skip)]
    if seen is not None:
        seen.update(result=result, board=board)
    cut = t.unpaged(pattern)
    if cut:
        print(f'mailbox not complete, {len(cut)} mail searches have more results')
        for kind, n in cut:
            print(f'{kind}|{n} messages read, more exist')
        print('Search again for each one with the same filters and offset set to the nextOffset the search returned, until no more results come back, '
              'add the new pages to the search file, run run_adapt.py, then run the triage and the gate again. If paging is not possible, write the truncated note and go on.')
        return 1
    classified = load_json(os.environ.get('BOARD_GATE_CLASSIFIED', CLASSIFIED)) or {}
    total = len(labelled(result))
    cids = card_cids(board)
    commit_cids = promise_cids(result, board)
    gaps = missing(result, cids, classified, is_scoped(board), promise_labels(result, board))
    for check_name, found in (("cards and commitment rows whose cid is not in the triage table", unknown_cids(result, board)),
                              ('promise rows that need your request\'s date', promise_due_gaps(result, board)),
                              ('cards that leave out someone still waiting', waiting_name_gaps(result, board)),
                              ('cards that spell a name two ways', card_name_gaps(result, board)),
                              ('commitment rows that name the wrong person', promiser_gaps(result, board))):
        if found:
            print(f'refused {len(found)} {check_name}')
            for label, note in found:
                print(f'{label}|{t.clean(note)}')
            print('Fix those rows in board.json, then run the gate again.')
            return 1
    acks = ack_reply_gaps(result, board)
    if acks:
        print(f'refused {len(acks)} cards that count an acknowledgement as a reply')
        for label, note in acks:
            print(f'{label}|{t.clean(note)}')
        print('Move those people from Replied to Waiting in the Responses line, then run the gate again.')
        return 1
    twins = duplicate_cards(board)
    if twins:
        print(f'refused {len(twins)} conversations with more than one card')
        for cid, subjects in twins:
            print(f'{cid}|{t.clean(subjects)}')
        print('Keep one card per conversation (the inbound card when both qualify, with "Also waiting on: names."), merge the asks into it, then run the gate again.')
        return 1
    noise = automated_cards(result, cids)
    if noise:
        print(f'refused {len(noise)} cards for automated mail')
        for label, subject in noise:
            print(f'{label}|{t.clean(subject)}')
        print('Take these cards out of board.json (an automated row needs no card and no reason), then run the gate again.')
        return 1
    if gaps:
        print(f'missing {len(gaps)} of {total} rows')
        for label, subject in gaps:
            print(f'{label}|{t.clean(subject)}')
        print('Give each one a card or a reason that starts with a code (ACK, INFO, DUP, REPLIED or LATER) in classified.json, then run the gate again.')
        return 1
    names = address_name_gaps(board)
    if names:
        print(f'names need work on {len(names)} cards')
        for label, subject in names:
            print(f'{label}|{t.clean(subject)}')
        print("Write each person's display name instead of the email address in board.json, then run the gate again.")
        return 1
    due_now = due_now_gaps(board)
    if due_now:
        print(f'sections need work on {len(due_now)} cards')
        for label, subject in due_now:
            print(f'{label}|{t.clean(subject)}')
        print('Move each of these cards from waitingYou to must in board.json (a card due today or overdue is Must do today), then run the gate again.')
        return 1
    events, cal_files = t.load_events()
    dues = due_gaps(result, board) + meeting_due_gaps(result, board, events)
    if dues:
        print(f'due dates need work on {len(dues)} rows')
        for label, subject in dues:
            print(f'{label}|{t.clean(subject)}')
        print('Fix the due of each one in board.json: a date only when the mail or promise names one, otherwise No due date, then run the gate again.')
        return 1
    answers = responses_gaps(board)
    if answers:
        print(f'responses missing on {len(answers)} waiting cards')
        for label, subject in answers:
            print(f'{label}|{t.clean(subject)}')
        print('Give each Waiting on others card its responses, such as "Replied: Bob Singh. Waiting: Carol Reyes." or "Replied: none. Waiting: Vendor Sales.", '
              'in board.json, then run the gate again.')
        return 1
    promises = commitment_gaps(result, board, classified)
    if promises:
        print(f'commitments need work on {len(promises)} rows')
        for label, subject in promises:
            print(f'{label}|{t.clean(subject)}')
        print('Write one commitment row per promise with the cid of its thread, or if the promise was kept or withdrawn later in the thread '
              'say so in classified.json as "KEPT: <words>" for that label, or "NOPROMISE: <words>" when the line holds no real promise, then run the gate again.')
        return 1
    addresses = {}
    for _, row in labelled(result):
        addresses.setdefault(row['cid'], set()).update([row.get('from') or ''] + list(row.get('to') or []) + list(row.get('cc') or []))
    meeting_lines(board, events, addresses)
    checked = [{'subject': row['subject'], 'from': row.get('from') if 'from' in row else ', '.join(row.get('to') or []), 'code': 'CHECK',
                'reason': f'Check it yourself, the board check could not confirm this row: {note}', 'link': row.get('link') or ''} for row, note in left or []]
    if skip:
        board['gateLeftOut'] = {'key': run_key(), 'rows': skip}
    write_excluded(os.environ.get('BOARD_GATE_BOARD', BOARD), board, excluded(result, cids, classified, commit_cids) + checked)
    folders = sorted({os.path.dirname(f) for f in cal_files})
    total += len(checked)
    print(f"ok {total} of {total} rows accounted, calendar {len(events)} events from {len(cal_files)} files in {', '.join(folders) or 'no folder'}, {promise_summary(result, classified)}")
    if checked:
        print(f"left out {len(checked)} rows the check could not pass after three fixes, listed under Left out of this brief: "
              + ', '.join(r['subject'] for r in checked))
    return 0


def mark(code, text):
    """Record the verdict in board.json: gate is ok or refused, and a refusal keeps its text. brief-ui refuses to draw or mail a board whose
    gate says refused, so a refused board is never shipped, in chat or in the email."""
    path = os.environ.get('BOARD_GATE_BOARD', BOARD)
    board = load_json(path)
    if board is None or code not in (0, 1):
        return
    board['gate'] = 'ok' if code == 0 else 'refused'
    if code == 1:
        board['gateRefusal'] = text.strip()
    else:
        board.pop('gateRefusal', None)
    with open(path, 'w', encoding='utf-8', newline='') as fh:
        json.dump(board, fh, ensure_ascii=False)


LAST_CHANCE = 3  # refusals of one row before the gate leaves that row out instead of blocking the whole brief
STRICT = os.environ.get('BOARD_GATE_STRICT', '1') == '1'  # strict: no row is ever left out, every refusal blocks the board


def refused_cids(text, result, board):
    """{cid: reason} for the rows a refusal names, or None when a line names no row (a mailbox that is not complete)."""
    by_label = {label: row for label, row in labelled(result)}
    cids = {row['cid'] for row in by_label.values()}
    cards = [c for key in SECTIONS for c in board.get(key) or [] if isinstance(c, dict)]
    out = {}
    for line in text.splitlines():
        m = re.match(r'^([^|\s]+)\|(.*)$', line.strip())
        if not m:
            continue
        key, note = m.groups()
        reason = (re.search(r'\(([^()]*)\)\s*$', note) or re.match(r'(.*)', note)).group(1).strip()
        if key in by_label:
            out[by_label[key]['cid']] = reason
        elif key in cids:
            out[key] = reason
        else:
            hit = [str(c.get('cid')) for c in cards if c.get('subject') and note.startswith(str(c['subject']))]
            if not hit or hit[0] not in cids:
                return None
            out[hit[0]] = reason
    return out or None


def run_key():
    """One key per run: the names of the saved List messages files, which are new for every run, so refusals of an earlier run in the
    same chat never count toward the last chance pass of this one."""
    names = sorted(os.path.basename(f) for f in glob.glob(os.environ.get('TRIAGE_MAIL_GLOB', t.MAIL_GLOB)))
    return hashlib.sha1('|'.join(names).encode()).hexdigest()[:12]


def tries_path():
    return os.path.join(os.path.dirname(os.environ.get('BOARD_GATE_BOARD', BOARD)), 'gate_tries.json')


def main():
    key = run_key()
    try:
        with open(tries_path(), encoding='utf-8') as fh:
            saved = json.load(fh)
        counts = dict(saved['rows']) if saved.get('key') == key else {}
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        counts = {}
    skip, seen, more = {}, {}, None
    for _ in range(25):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = check(skip, seen)
        if code != 1:
            break
        more = refused_cids(buf.getvalue(), seen.get('result') or {'conversations': [], 'awaiting': []}, seen.get('board') or {})
        # last chance only for a row refused LAST_CHANCE times itself, a row the agent has not seen refused yet gets its fixes
        ripe = {} if STRICT else {c: r for c, r in (more or {}).items() if counts.get(c, 0) >= LAST_CHANCE}
        if not ripe:
            break
        skip.update(ripe)
    print(buf.getvalue(), end='')
    mark(code, buf.getvalue())
    if code == 1:
        for c in more or {}:
            counts[c] = counts.get(c, 0) + 1
    else:
        counts = {}
    try:
        with open(tries_path(), 'w', encoding='utf-8') as fh:
            json.dump({'key': key, 'rows': counts}, fh)
    except OSError:
        pass
    return code

if __name__ == '__main__':
    sys.exit(main())
