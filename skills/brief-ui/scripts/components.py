#!/usr/bin/env python3
"""Shared logic of the unified Outlook action board renderer.

Everything both modes need and no markup: validation, dates and days, the KPI numbers, and the plain
values of a card, a commitment row and a meeting. chat_ui.py and email_ui.py turn these into HTML,
so the two outputs show the same content in the same order.
"""
import datetime
import math
import re

TITLE = 'Daily'
# key, title, tone. The tone picks the colour of the section dot and the KPI edge on both pages.
SECTIONS = (
    ('must', 'Must do today', 'bad'),
    ('waitingYou', 'Waiting on your response', 'warn'),
    ('waiting', 'Waiting on others', 'teal'),
    ('review', 'Review quickly', 'green'),
)
MONTHS = {m: i + 1 for i, m in enumerate(('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'))}
# Link of the button "Open the live board in Glean". Opens the agent run page.
# shortcut: the agent id is fixed here, set it to the published agent when V2 is published and build the zip again.
LIVE_LINK = 'https://app.glean.com/chat/agents/9953ac0a90ab49c9b72298bfd3b89815?qe=https%3A%2F%2Fperimeterhealthcare-be.glean.com'


def run_link(data):
    """The link behind the Glean Agent button: this run's own chat when the board carries its chatId, else the agent page."""
    cid = text(data.get('chatId')).strip().lower() if isinstance(data, dict) else ''
    return f'https://app.glean.com/chat/{cid}?qe=https%3A%2F%2Fperimeterhealthcare-be.glean.com' if re.fullmatch(r'[0-9a-f]{32}', cid) else LIVE_LINK


class StructuralError(Exception):
    """The JSON does not have the shape of the contract. Carries the path of the offending value."""

    def __init__(self, path, message):
        super().__init__(f'{path}: {message}')


def text(value):
    if isinstance(value, (list, tuple)):
        return '\n'.join(text(v) for v in value)
    return '' if value is None else str(value)


def has(value):
    return bool(text(value).strip())


def escape(value):
    return text(value).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')


def esc(value):
    """HTML escape of the four characters & < > ". A missing or empty value is written as "not given"."""
    return escape(value) if has(value) else 'not given'


def number(value):
    try:
        n = float(text(value).strip())
    except ValueError:
        return 0
    return int(n) if math.isfinite(n) else 0


def plural(n, word):
    return f'{n} {word}{"" if n == 1 else "s"}'


def initials(name):
    return ''.join(w[0].upper() for w in text(name).split()[:2]) or '?'


def flag(value):
    """True for a real mark. The strings "false", "no", "none" and "not given" mean the mark is absent."""
    if isinstance(value, str):
        return value.strip().lower() not in ('', 'false', 'no', 'none', 'not given')
    return bool(value)


def demark(value):
    """Plain text from light markdown: drop ** and __ emphasis marks and a leading list bullet (- * or bullet)."""
    s = re.sub(r'\*\*|__', '', text(value))
    return re.sub(r'^\s*[-*•]\s+', '', s)


def https_link(value):
    u = text(value).strip()
    return u if u.lower().startswith('https://') else ''


def date_of(value):
    m = re.search(r'([A-Z][a-z]{2}) (\d{1,2}), (\d{4})', text(value))
    if not m or m.group(1) not in MONTHS:
        return None
    try:
        return datetime.date(int(m.group(3)), MONTHS[m.group(1)], 1).toordinal() + int(m.group(2)) - 1
    except ValueError:
        return None


def today_str():
    """Today as "Nov 27, 2026", the date form the board uses. The AS_OF_DATE input is gone, so asOf is always the real date."""
    d = datetime.date.today()
    return f'{list(MONTHS)[d.month - 1]} {d.day}, {d.year}'


def days_from_due(due, as_of):
    """Whole days between the first date in the due text and as_of, only when the due text ends with "passed", else 0."""
    if not re.search(r'passed\s*\Z', text(due)):
        return 0
    start, end = date_of(due), date_of(as_of)
    if start is None or end is None:
        return 0
    return max(0, end - start)


def due_state(due, as_of):
    """overdue, today, dated or none, from the due text of a card. No date in the text means none."""
    if re.search(r'passed\s*\Z', text(due)):
        return 'overdue'
    day, today = date_of(due), date_of(as_of)
    if day is None or today is None:
        return 'none'
    return 'today' if day == today else 'dated' if day > today else 'overdue'


def days_of(c, as_of):
    return days_from_due(c.get('due'), as_of) if c.get('days') is None else number(c['days'])


def inbound_days(c, as_of, n):
    """(label, tone) of the day badge, in words: 7 days overdue, Due today, Due tomorrow, Due in 4 days or No due date.
    Tone is late from 5 days overdue, mid below that and when due today, ok otherwise."""
    if n > 0:
        return plural(n, 'day') + ' overdue', 'late' if n >= 5 else 'mid'
    state = due_state(c.get('due'), as_of)
    if state == 'today':
        return 'Due today', 'mid'
    if state == 'dated':
        d = date_of(c.get('due')) - date_of(as_of)
        return ('Due tomorrow' if d == 1 else f'Due in {d} days'), 'ok'
    return ('Overdue', 'mid') if state == 'overdue' else ('No due date', 'ok')


def waiting_days(n, overdue=False):
    """Waiting 3 days, or Waiting 9 days, overdue when the sent ask is past its deadline."""
    return f'Waiting {plural(n, "day")}' + (', overdue' if overdue else ''), 'late' if n >= 8 else 'mid' if n >= 4 else 'ok'


# ---- plain values of one card -------------------------------------------

def tags(c):
    out = ['VIP'] if flag(c.get('vip')) else []
    return out + ([f'Topic: {c["topic"]}'] if flag(c.get('topic')) else [])


ACTION_TYPES = ('reply', 'review', 'approve', 'send', 'decide', 'complete', 'attend')


def first_name(person):
    return re.sub(r'\s*\(.*?\)', '', text(person)).strip().split(' ')[0]


def action_sentence(c):
    """The Action field as a short sentence, or '' when the ask bar already says it. Reply becomes "Reply to Carol". Any other bare
    type word (Review, Approve, Send, Decide, Complete, Attend) is dropped because the ask is already a sentence. A value that is
    already a sentence stays as it is."""
    raw = text(c.get('action')).strip().rstrip('.').strip()
    kind = raw.lower()
    if kind == 'reply':
        who = first_name(c.get('person'))
        return f'Reply to {who}' if who else 'Reply'
    return '' if not raw or kind in ACTION_TYPES else raw


def sent_to(ownership):
    """Ownership as who the email was sent to: You, You (Cc), or the original word when it is something else."""
    raw = text(ownership).strip()
    if raw.lower() in ('owned', 'direct'):
        return 'You'
    return 'You (Cc)' if raw.lower() == 'cc' else raw


def updates_text(c):
    """Original, Latest, More and Also as (label, value) rows, one per line on the page. Empty fields are left out."""
    first, last = text(c.get('original')).strip(), text(c.get('latest')).strip()
    twin = bool(first) and first.lower() == last.lower()  # one email in the thread: both rows would say the same thing
    return [(label, text(c.get(key)).strip()) for label, key in
            (('Original ask', 'original'), ('Latest update', 'latest'), ('Other asks', 'more'), ('Also waiting on', 'also'))
            if has(c.get(key)) and not (twin and key in ('original', 'latest'))]


def draft_view(c):
    """The reply draft of a card for the review panel, or None. state is ready or rewritten. original is the mail being answered."""
    d = c.get('draft')
    if not isinstance(d, dict) or not has(d.get('body')):
        return None
    state = text(d.get('state')).strip().lower()
    o = c.get('originalMail') if isinstance(c.get('originalMail'), dict) else {}
    return {'state': state if state in DRAFT_STATES else 'ready', 'body': text(d.get('body')).strip(), 'to': text(d.get('to')),
            'link': https_link(d.get('link')), 'from': text(o.get('from')), 'when': text(o.get('when')), 'original': text(o.get('body')).strip()}


DRAFT_STATES = {'ready': 'Draft ready', 'rewritten': 'Rewritten'}


def inbound_view(c, as_of):
    n = days_of(c, as_of)
    label, tone = inbound_days(c, as_of, n)
    return {'who': c.get('person'), 'subject': c.get('subject'), 'tags': tags(c), 'days': label, 'tone': tone, 'n': n,
            'ask_label': 'What you need to do', 'ask': c.get('ask'), 'why': c.get('why'),
            'line': [("Why it's here", c.get('why')), ('Due', c.get('due'))] + ([('How sure we are', c.get('confidence'))] if has(c.get('confidence')) and text(c.get('confidence')).strip().lower() != 'high' else []),
            'grid': ([('What to do', action_sentence(c))] if action_sentence(c) else []) + [('Sent to', sent_to(c.get('ownership'))), ('Emails in thread', c.get('messages'))],
            'updates': updates_text(c), 'link': https_link(c.get('link')), 'due_state': due_state(c.get('due'), as_of), 'draft': draft_view(c)}


def waiting_view(c):
    n = number(c.get('daysWaiting'))
    label, tone = waiting_days(n, text(c.get('staleness')).strip().lower() == 'overdue')
    line = [('Follow-up', c.get('followUp'))] + ([('Responses', c.get('responses'))] if has(c.get('responses')) else [])
    grid = [('Sent', c.get('sent'))] + ([('Responses', c.get('responses'))] if has(c.get('responses')) else [])
    return {'who': c.get('recipients'), 'subject': c.get('subject'), 'tags': tags(c), 'days': label, 'tone': tone, 'n': n,
            'ask_label': 'You asked', 'ask': c.get('asked'), 'why': c.get('why'), 'line': line, 'grid': grid,
            'updates': '', 'link': https_link(c.get('link')), 'due_state': 'none', 'draft': draft_view(c)}


def view_of(key, c, as_of):
    return waiting_view(c) if key == 'waiting' else inbound_view(c, as_of)


def commit_view(r, kind):
    """One commitment. The headline always names the person: when the first name is not already in the promise text it is added, after the
    action for the user's own promise ("Send the revised forecast for Dana"), in front for a promise made to the user ("Ravi: Approve the budget"). The sentence says who promised whom. The link is the Outlook message the promise came from."""
    who, what = text(r.get('who')), demark(r.get('what'))
    first = first_name(who)
    # mine: the user acts, so the name goes after the action ("Send the forecast for Dana"), others: the person acts ("Dana: Send the forecast")
    if not first or first.lower() in what.lower():
        headline = what
    else:
        headline = f"{what.rstrip(' .')} for {first}" if kind == 'mine' else f'{first}: {what}'
    sentence = (f'You promised {who}' if kind == 'mine' else f'{who} promised you') if who else ('You made this promise' if kind == 'mine' else 'Promised to you')
    due = text(r.get('due')).strip()
    due = due if due and due.lower() != 'not given' else 'No due date'
    return {'badge': initials(who) if who else '?', 'who': who, 'what': what, 'headline': headline, 'sentence': sentence, 'due': due,
            'status': text(r.get('status')), 'overdue': flag(r.get('overdue')), 'link': https_link(r.get('link')), 'kind': kind}


LEVEL_ORDER = {'first': 0, 'look': 1, 'none': 2}
LEVEL_LABEL = {'first': 'Prepare first', 'look': 'Worth a look', 'none': 'Nothing needed'}
LEVEL_TONE = {'first': 'late', 'look': 'mid', 'none': 'ok'}
MATCH_WORDS = {'high': 'strong match', 'medium': 'possible match', 'low': 'weak match'}
ALERT_LINE = re.compile(r'^alert:\s*(.*)$', re.I)
BOARD_LINE = re.compile(r'^on the board:\s*(?P<subject>.*?)\s*\((?P<person>.*)\),\s*due\s*(?P<due>.*)$', re.I)
PROMISE_LINE = re.compile(r'^your promise:\s*(?P<what>.*?),\s*due\s*(?P<due>.*)$', re.I)
THREAD_HEAD = re.compile(r'^(?:(?P<a>high|medium|low)\b[\s:,-]*(?P<s1>.*)|(?P<s2>.*?)\s*[|,]\s*(?P<b>high|medium|low)(?: confidence)?\s*)$', re.I)
NO_MAIL = re.compile(r'^no related (e-?mail|mail|thread)s?( found)?\.?$', re.I)
PART_LINE = re.compile(r'^(status|open|still open)\s*:\s*(.*)$', re.I)


def meeting_parts(rest, as_of, links=None):
    """Sort the lines of one Meeting prep entry. The gate's own lines (Alert, On the board, Your promise) are facts and are read exactly. The sub-agent's
    thread blocks (a head with its match level, then Status and Open lines) are read too. Whatever is left stays a plain note."""
    alerts, board, promises, threads, notes = [], [], [], [], []
    for line in rest:
        a, b, c = ALERT_LINE.match(line), BOARD_LINE.match(line), PROMISE_LINE.match(line)
        head = THREAD_HEAD.match(line) if not (a or b or c) else None
        if a:
            alerts.append(a.group(1).strip())
        elif b or c:
            g = (b or c).groupdict()
            due = g['due'].strip()
            n = days_from_due(due, as_of)
            label, tone = inbound_days({'due': due}, as_of, n)
            state = due_state(due, as_of)
            subject = (g['subject'] if b else g['what']).strip()
            item = {'badge': label, 'when': label[:1].lower() + label[1:], 'tone': tone, 'state': state, 'days': n, 'subject': subject, 'link': (links or {}).get(subject.lower(), '')}
            if b:
                board.append(dict(item, text=f"{subject} with {g['person'].strip()}"))
            else:
                promises.append(dict(item, text=f"You promised: {subject}"))
        elif head and (head.group('s1') or head.group('s2')):
            level = (head.group('a') or head.group('b')).lower()
            threads.append({'subject': (head.group('s1') or head.group('s2')).strip(' :|-'), 'match': MATCH_WORDS[level], 'level': level, 'status': [], 'open': []})
        elif threads and PART_LINE.match(line):
            key, value = PART_LINE.match(line).groups()
            threads[-1]['open' if key.lower() != 'status' else 'status'].append(value.strip())
        elif threads and not NO_MAIL.match(line):
            threads[-1]['status'].append(line.strip())
        elif not NO_MAIL.match(line):
            notes.append(line)
    for t in threads:
        t['status'], t['open'] = ' '.join(t['status']).strip(), ' '.join(t['open']).strip()
    return alerts, board, promises, threads, notes


def meeting_importance(vip, alerts, board, promises, threads):
    """(level, why). first: a related card or a promise is overdue or due today, or a VIP comes and there is something to read. look: a VIP, a related email,
    a related card or promise, or a clash with another meeting. none: nothing the calendar or the board could prove. Saved topics only tag the card.
    The sentence names the two strongest reasons."""
    due_now = [x for x in board + promises if x['state'] in ('overdue', 'today')]
    clash = [x for x in alerts if re.match(r'(overlaps|back to back)', x, re.I)]
    reasons = []
    for x in due_now[:2]:
        when = 'due today' if x['state'] == 'today' else (plural(x['days'], 'day') + ' overdue' if x['days'] else 'overdue')
        reasons.append(f"{x['subject']} is {when}")
    if vip:
        reasons.append('A VIP is attending')
    for x in clash[:1]:
        reasons.append(('It is ' if x.lower().startswith('back to back') else 'It ') + x[0].lower() + x[1:])
    if threads:
        reasons.append(plural(len(threads), 'related email'))
    has_content = bool(threads or board or promises)
    level = 'first' if due_now or (vip and has_content) else 'look' if vip or has_content or clash else 'none'
    return level, ('. '.join(reasons[:2]) + '.') if reasons and level != 'none' else ''


def meeting_views(m, as_of='', links=None, topics=()):
    """One view per meeting: the title and time, the VIP and topic tags, how important the prep is (script-rated, see meeting_importance), a why sentence, what to do first, the related
    emails with where they stand and what is open, the heads-up lines and the left-over notes. links maps a lower case card subject or promise text to its Outlook link, so each
    item under Before the meeting can point to its source. The meetings are sorted by importance, then by their order in the calendar."""
    out = []
    for pending, entries in ((False, m['entries']), (True, m['unsummarized'])):
        for entry in entries:
            first, *rest = text(entry).split('\n')
            link = ''
            for line in list(rest):
                if line.strip().lower().startswith('link:'):
                    link = https_link(line.strip()[5:])
                    rest.remove(line)
            cut = first.rfind(', ')
            title, when = (first, '') if cut == -1 else (first[:cut], first[cut + 2:])
            title = demark(title)
            vip = bool(re.search(r'\(vip\)|^vip\s*[:|]', title, re.I))
            title = re.sub(r'\s*\(vip\)|^vip\s*[:|]\s*', '', title, flags=re.I).strip()
            lines = [demark(x).strip() for x in rest if demark(x).strip()]
            alerts, board, promises, threads, notes = meeting_parts(lines, as_of, links)
            level, why = ('none', '') if pending else meeting_importance(vip, alerts, board, promises, threads)
            heads = [x for x in alerts if not re.match(r'nothing to prep', x, re.I)]
            seen = ' '.join([title] + [t['subject'] for t in threads] + notes)
            tags = (['VIP'] if vip else []) + [f'Topic: {w}' for w in topics if mentions(seen, [w])]
            out.append({'title': title, 'time': demark(when), 'tags': tags, 'level': level, 'level_label': '' if pending else LEVEL_LABEL[level], 'level_tone': LEVEL_TONE[level], 'why': why,
                        'todo': board + promises, 'threads': threads, 'alerts': heads, 'notes': notes, 'pending': pending, 'link': link})
    out.sort(key=lambda v: (v['pending'], LEVEL_ORDER[v['level']]))
    for n, v in enumerate(out, 1):
        v['rank'] = n
    return out


EXCLUDED_LABELS = {'IGNORED': 'Ignored', 'AUTO': 'Automated', 'ACK': 'Acknowledged', 'INFO': 'No ask', 'DUP': 'Duplicate', 'REPLIED': 'Replied', 'LATER': 'Hidden by setting',
                   'COMMIT': 'In Commitments', 'KEPT': 'Promise kept or withdrawn', 'NOASK': 'No ask', 'NOPROMISE': 'No real promise', 'CHECK': 'Check it yourself'}


def show_left_out(data):
    """False when the SHOW_LEFT_OUT setting is no: board.json then lists leftOut in hide. Only the display is hidden, the rows stay in the board and the gate still counts them."""
    return not (isinstance(data.get('hide'), list) and 'leftOut' in data['hide'])


def excluded_views(data):
    """The list "Left out of this brief": the mail the run saw and did not turn into a card. The gate writes it into board.json,
    never the model. Each row has subject, sender, a label, the reason and the Outlook link (https only)."""
    rows = data.get('excluded')
    if not isinstance(rows, list):
        return []
    return [{'subject': text(r.get('subject')), 'from': text(r.get('from')), 'label': EXCLUDED_LABELS.get(text(r.get('code')).upper(), 'Left out'),
             'reason': text(r.get('reason')), 'link': https_link(r.get('link'))} for r in rows if isinstance(r, dict)]


GREETING = re.compile(r"^(hi|hello|hey|dear|good (morning|afternoon|evening))\b(\s+[\w.'-]+){0,3}$", re.I)


def greeting_only(value):
    """True when the text is only a salutation such as "Hi Sam,". Such an ask was copied from the top of the email, not written."""
    s = text(value).strip().rstrip(',:!').strip()
    return bool(s) and bool(GREETING.match(s))


def greeting_cards(data):
    """[(section, subject)] of every card whose ask (or asked, for a sent request) is only a greeting."""
    out = []
    for key, field in (('must', 'ask'), ('waitingYou', 'ask'), ('review', 'ask'), ('waiting', 'asked')):
        for c in data.get(key) or []:
            if isinstance(c, dict) and greeting_only(c.get(field)):
                out.append((key, text(c.get('subject'))))
    return out


def join_people(data):
    """A person or recipients value written as a list becomes one plain text ("Alice Morgan, Bob Singh"), never a printed list."""
    if not isinstance(data, dict):
        return data
    for key, who in (('must', 'person'), ('waitingYou', 'person'), ('review', 'person'), ('waiting', 'recipients')):
        for c in data.get(key) or []:
            if isinstance(c, dict) and isinstance(c.get(who), list):
                c[who] = ', '.join(text(x) for x in c[who] if text(x).strip())
    return data


def mark_vip_topics(data):
    """Set vip on a card whose person (or recipients, for a sent request) holds a saved VIP entry as a whole word, and topic on a card
    whose subject or ask holds a saved TOPIC phrase. The saved list is the vipLine. VIP follows the list alone, a VIP mark the list does
    not support is removed. A topic the agent set by meaning stays. With no saved list the agent's marks are left as they are."""
    if not isinstance(data, dict):
        return data
    vips, topics = [], []
    for entry in vip_pills(data.get('vipLine')):
        kind, _, value = entry.partition(':')
        value = value.strip()
        if value and kind.strip().upper() == 'VIP':
            vips.append(value)
        elif value and kind.strip().upper() == 'TOPIC':
            topics.append(value)
    if not vips and not topics:
        return data
    for key, who in (('must', 'person'), ('waitingYou', 'person'), ('review', 'person'), ('waiting', 'recipients')):
        for c in data.get(key) or []:
            if not isinstance(c, dict):
                continue
            if any(re.search(rf'(?<!\w){re.escape(v)}(?!\w)', text(c.get(who)), re.I) for v in vips):
                c['vip'] = True
            else:
                c.pop('vip', None)
            hit = next((t for t in topics if re.search(rf'(?<!\w){re.escape(t)}(?!\w)', f"{text(c.get('subject'))} {text(c.get('ask') or c.get('asked'))}", re.I)), None)
            if hit and not flag(c.get('topic')):
                c['topic'] = hit  # topics also go by meaning: a topic the agent already set stays, an exact phrase match is added
    return data


def tagged(c):
    return flag(c.get('vip')) or flag(c.get('topic'))


def order_cards(data):
    """Sort the cards of each section by due date (earliest, so overdue, first, no date last), and on the same date VIP or topic cards first.
    Waiting on others has no due date, there the longest wait comes first, then VIP or topic. Equal cards keep the agent's order."""
    if not isinstance(data, dict):
        return data
    for key in ('must', 'waitingYou', 'review', 'waiting'):
        cards = data.get(key)
        if not isinstance(cards, list) or not all(isinstance(c, dict) for c in cards):
            continue
        if key == 'waiting':
            data[key] = sorted(cards, key=lambda c: (-number(c.get('daysWaiting')), not tagged(c)))
        else:
            data[key] = sorted(cards, key=lambda c: (date_of(c.get('due')) is None, date_of(c.get('due')) or 0, not tagged(c)))
    return data


def vip_pills(line):
    """Split the agent-written VIP and topics line into pills. Splits on "|" and, defensively, at each new
    VIP: or TOPIC: entry even when the model wrote them run together with no separator."""
    parts = re.split(r'\s*\|\s*|\s+(?=(?:VIP|TOPIC):)', text(line).strip())
    return [s.strip() for s in parts if s.strip()]


# ---- KPI tiles ----------------------------------------------------------

def saved_entries(data):
    """The saved VIP names and topic phrases from vipLine."""
    vips, topics = [], []
    for entry in vip_pills(data.get('vipLine')):
        kind, _, value = entry.partition(':')
        value = value.strip()
        if value and kind.strip().upper() == 'VIP':
            vips.append(value)
        elif value and kind.strip().upper() == 'TOPIC':
            topics.append(value)
    return vips, topics


def mentions(value, words):
    return any(re.search(rf'(?<!\w){re.escape(w)}(?!\w)', text(value), re.I) for w in words)


def kpis(data, lists, commit=None, meet=None):
    """One tile per section the board shows, in board order. Every tile is built the same way: the section name, its count, the section
    colour, a click that jumps to the section, and the same note line, "VIP or topic: N", shown even when N is 0. A section hidden by a
    SHOW_ setting has no tile. Meeting prep has a tile only when the run read the calendar (meet is not None). commit and meet are the
    view rows of those two sections."""
    hide = set(data.get('hide') or []) if isinstance(data.get('hide'), list) else set()
    vips, topics = saved_entries(data)

    def tile(label, value, tone, target, vip, calc=''):
        # calc tells the chat page how to recount the tile after an Ignore: sec:<key>, or empty for a count that never changes
        return {'label': label, 'value': value, 'unit': '', 'tone': tone, 'target': target, 'calc': calc, 'note': f'VIP or topic: {vip}'}
    out = []
    for key, title, tone in SECTIONS:
        if key != 'must' and key in hide:
            continue
        items = lists[key]
        out.append(tile(title, len(items), tone, key, sum(1 for c in items if tags(c)), f'sec:{key}'))
    if 'commitments' not in hide:
        rows = commit or []
        vip = sum(1 for r in rows if mentions(r.get('sentence'), vips) or mentions(r.get('headline'), vips + topics))
        out.append(tile('Commitments', len(rows), 'plum', 'commit', vip))
    if meet is not None:
        vip = sum(1 for m in meet if m.get('tags') or mentions(' '.join([text(m.get('title'))] + [text(x) for x in m.get('notes') or []]), vips + topics))
        out.append(tile('Meeting prep', len(meet), 'pink', 'meet', vip))
    return out


# ---- validation ---------------------------------------------------------

def object_list(value, path):
    if value is None:
        return []
    if not isinstance(value, list):
        raise StructuralError(path, 'not a list')
    for i, item in enumerate(value):
        if not isinstance(item, dict):
            raise StructuralError(f'{path}[{i}]', 'not an object')
    return value


def object_of(value, path):
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise StructuralError(path, 'not an object')
    return value


def object_notes(data):
    notes = data.get('notes') if data.get('notes') is not None else []
    if not isinstance(notes, list):
        raise StructuralError('notes', 'not a list')
    return notes


def check(data):
    """Validate the board and return (lists, commit_rows, meet, notes). A mode key in an older board is ignored."""
    if not isinstance(data, dict):
        raise StructuralError('board', 'not an object')
    lists = {key: object_list(data.get(key), key) for key, *_ in SECTIONS}
    c = object_of(data.get('commitments'), 'commitments')
    commit = {k: object_list(c.get(k), f'commitments.{k}') for k in ('mine', 'others')}
    m = object_of(data.get('meetings'), 'meetings')
    meet = {}
    for k in ('entries', 'unsummarized'):
        meet[k] = m.get(k) if m.get(k) is not None else []
        if not isinstance(meet[k], list):
            raise StructuralError(f'meetings.{k}', 'not a list')
    return lists, commit, meet, object_notes(data)
