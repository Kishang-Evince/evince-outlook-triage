#!/usr/bin/env python3
"""Step 1C triage table for the Outlook action board.

Usage: python3 triage.py
Reads the List messages results that the run saved (the files of the agent sandbox, newest file wins for a message) and prints a compact table.
First line: files N conversations C awaiting A. With no saved files it prints only: files 0
One line per inbound conversation (I1, I2, ... newest first), then one line per sent conversation (W1, W2, ...).
The table holds facts only. It never decides that a request was answered, the model keeps that judgment.
Nothing is written or sent.
"""
import glob
import datetime
import html
import json
import os
import re
import sys

WORKDIR = os.environ.get('TRIAGE_WORKDIR', 'triage_work')  # the run folder: mail_*.json, calendar_*.json, bodies.json, board.json
MAIL_GLOB = os.path.join(WORKDIR, 'mail_*.json')
BODIES = os.path.join(WORKDIR, 'bodies.json')
BRIEF_PREFIXES = ('daily brief:', 'weekly brief:')
AUTO_SENDER = re.compile(r'no[-_.]?reply|do[-_.]?not[-_.]?reply|mailer-daemon|postmaster|notifications?@|newsletter|updates?(@|$)|[a-z]updates@')
AUTO_SUBJECT = ('automatic reply', 'automatic response', 'autoreply', 'out of office', 'undeliverable', 'delivery status notification',
                'automatische antwort', 'r\u00e9ponse automatique', 'respuesta autom\u00e1tica', 'mail delivery failed', 'delivery failure')


def is_automated(sender, subject):
    """Mail no person wrote for the owner: a no-reply or newsletter sender, or an automatic reply.
    shortcut: names only, a person who writes from a robot address is missed, extend the pattern when that happens."""
    return bool(AUTO_SENDER.search(str(sender or '').lower())) or str(subject or '').strip().lower().startswith(AUTO_SUBJECT)


def find_messages(obj, out):
    """Every message-like object (conversationId plus a received or sent time), whatever the nesting of the saved result."""
    if isinstance(obj, dict):
        if 'conversationId' in obj and ('receivedDateTime' in obj or 'sentDateTime' in obj) and obj.get('isDraft') is not True:
            out.append(obj)
        for v in obj.values():
            find_messages(v, out)
    elif isinstance(obj, list):
        for v in obj:
            find_messages(v, out)


def load_mail(pattern):
    paths = sorted(glob.glob(pattern), key=lambda p: (os.path.getmtime(p), p))
    by_key = {}
    for path in paths:
        try:
            with open(path, encoding='utf-8') as fh:
                found = []
                find_messages(json.load(fh), found)
        except (OSError, ValueError):
            continue
        for m in found:
            by_key[m.get('id') or (m.get('conversationId'), m.get('receivedDateTime'), m.get('sentDateTime'))] = m
    return list(by_key.values())


PAGE_LIMITS = {'unread': 50, 'read': 100, 'sent': 100}  # the top of each Step 1 query
if os.environ.get('TRIAGE_PAGE_LIMIT'):  # the connector search returns 25 a page
    PAGE_LIMITS = dict.fromkeys(PAGE_LIMITS, int(os.environ['TRIAGE_PAGE_LIMIT']))


def page_kind(found):
    """unread, read or sent for the messages of one saved List messages result, '' for an empty result."""
    if not found:
        return ''
    sent = sum(1 for m in found if not m.get('receivedDateTime'))
    unread = sum(1 for m in found if m.get('receivedDateTime') and m.get('isRead') is False)
    if sent * 2 > len(found):
        return 'sent'
    return 'unread' if unread * 2 > len(found) else 'read'


def unpaged(pattern):
    """[(kind, count)] for every saved result that is full (it holds the top of its query) and has no later result of the same kind or
    an empty one after it. Such a result was cut at the limit and its next page was never fetched. The token itself is not saved, so a
    full page counts as possibly cut until a later fetch of the same kind exists."""
    files = []
    for path in sorted(glob.glob(pattern), key=lambda p: (os.path.getmtime(p), p)):
        try:
            with open(path, encoding='utf-8') as fh:
                found = []
                find_messages(json.load(fh), found)
        except (OSError, ValueError):
            continue
        files.append((page_kind(found), len(found)))
    out = []
    for i, (kind, n) in enumerate(files):
        if kind and n >= PAGE_LIMITS[kind] and not any(k in (kind, '') for k, _ in files[i + 1:]):
            out.append((kind, n))
    try:  # incomplete.json, written by run_adapt.py: {"unread": 25} for a folder whose search said more results exist
        with open(os.path.join(os.path.dirname(pattern), 'incomplete.json'), encoding='utf-8') as fh:
            out += [(k, int(v)) for k, v in sorted(json.load(fh).items()) if k in PAGE_LIMITS]
    except (OSError, ValueError, AttributeError):
        pass
    return out


def when(m):
    return str(m.get('receivedDateTime') or m.get('sentDateTime') or '')


def address(person):
    a = person.get('emailAddress') if isinstance(person, dict) else None
    return str(a.get('address') if isinstance(a, dict) else '').strip().lower()


def addresses(m, key):
    people = m.get(key)
    found = [address(p) for p in people] if isinstance(people, list) else []
    return [a for a in found if a]


def display_names(msgs):
    """{address: display name} from the senders and recipients of these messages, only names that are not the address itself."""
    found = {}
    for m in msgs:
        for p in [m.get('from')] + list(m.get('toRecipients') or []) + list(m.get('ccRecipients') or []):
            a = p.get('emailAddress') if isinstance(p, dict) else None
            if isinstance(a, dict):
                addr, name = str(a.get('address') or '').strip().lower(), str(a.get('name') or '').strip()
                if addr and name and name.lower() != addr:
                    found.setdefault(addr, name)
    return found


def norm_subject(value):
    return re.sub(r'^\s*((re|fw|fwd)\s*:\s*)+', '', str(value or ''), flags=re.I).strip().lower()


def owner(mail):
    """The mailbox owner, as the address that is most often a To recipient. Inbound mail is addressed to the owner, sent mail to many others.
    A tie for first place means no clear owner, then only the missing receivedDateTime marks a sent message.
    shortcut: breaks for a mailbox of mostly bcc mail, set an explicit address when that matters."""
    counts = {}
    for m in mail:
        for a in addresses(m, 'toRecipients'):
            counts[a] = counts.get(a, 0) + 1
    ranked = sorted(counts.values(), reverse=True)
    if not ranked or (len(ranked) > 1 and ranked[0] == ranked[1]):
        return ''
    return max(sorted(counts), key=lambda a: counts[a])


def is_inbound(m, me):
    """Sent messages carry no receivedDateTime, or the run asked for both times and the sender is the owner."""
    if not m.get('receivedDateTime'):
        return False
    return not (me and address(m.get('from')) == me)


def own_brief(m, me):
    """The brief this agent mailed to the user. Step 1 removes it, so the table leaves it out too."""
    if not str(m.get('subject') or '').strip().lower().startswith(BRIEF_PREFIXES):
        return False
    if not is_inbound(m, me):
        return True
    return address(m.get('from')) in addresses(m, 'toRecipients')


def age_days(newest, today):
    """Whole days between the date of the newest message (the date part of its ISO time) and today (a date or YYYY-MM-DD, default today in UTC)."""
    day = datetime.date.fromisoformat(str(today)) if today else datetime.datetime.now(datetime.timezone.utc).date()
    try:
        return (day - datetime.date.fromisoformat(newest[:10])).days
    except ValueError:
        return 0


PROMISE = re.compile(r"\b(I|we)('ll| will| shall| am going to|'m going to|'m making sure| am making sure)\b|\bwill be (provided|sent|shared|delivered|ready)\b", re.I)
NOT_A_PROMISE = re.compile(r"\b(can't|cannot|won't|will not|not|never|if|unless|automatically)\b|\bout of (the )?office\b", re.I)
QUOTE_START = re.compile(r'^\s*(>|On .{0,120} wrote:\s*$)', re.I)
# quoted older text anywhere in a preview: an Outlook rule line, a From/Sent header, or an inline "On ... wrote:"
QUOTE_ANYWHERE = re.compile(r'_{5,}|\bFrom:\s.*?\bSent:|\bOn\b.{0,120}?\bwrote:', re.I | re.S)


# Ask wording, from business email guides (VOA Learning English, Espresso English, MSU softening phrases, Hiver) and the test mails.
# Each entry is one kind of ask. A sentence asks when any entry matches and NOT_ASKING does not.
ASK_KINDS = {
    'question or please': r"\?|\bplease\b|\bkindly\b",
    'modal': r"\b(can|could|would|will) you\b|\b(would|do) you (mind|think you|be able|be willing|have time)\b|\b(would|is) it (be )?(possible|okay|ok) (for you|if)\b"
             r"|\bany (chance|possible way) (you|for you)\b|\bare you able to\b|\bmay I ask\b",
    'need': r"\byou( will| ?'ll| would| ?'d)? need to\b|\byou (must|have to|are expected to)\b|\bneed you\b|\bneeds? your\b|\b(it'?s|it is) on you to\b"
            r"|\b(I|we)( do| still| really| will| would| ?'ll| ?'d)? need\b.{0,40}\b(from you|you to|your)\b|\bneed from you\b"
            r"|\b(one thing|what|all) (I|we) need\b|\bI'?m going to need\b|\byour (input|approval|sign-?off|feedback|review|go-ahead|decision|answer|confirmation) (is )?(needed|required)\b"
            r"|\b(awaiting|waiting (on|for)) your\b|\bpending your\b",
    'hedged': r"\bI was (wondering|hoping) if\b|\bI was hoping you\b|\bI'?m hoping you\b|\bit would (help|be great|be nice|be good|be helpful) if\b"
              r"|\b(I|we) would (really )?(appreciate|be grateful)\b|\byour (assistance|help) with\b|\b(I|we) (kindly )?request\b|\brequesting (that )?you\b",
    'command': r"^(\w+,\s*)?(please |kindly )?(send|share|review|approve|confirm|sign|check|update|complete|submit|return|provide|forward|book|schedule|fill"
               r"|finali[sz]e|decide|look over|take a look)(?=\s)",  # a following space keeps "Sign-off request" and "Review:" out
    'feedback': r"\b(your|any) (thoughts|feedback|input|insights|comments|views) on\b|\blet me know\b|\bget back to me\b|\bkeep me posted\b"
                r"|\blooking forward to your (reply|thoughts|feedback|response)\b|\bwhen you (have|get) a (chance|moment|minute)\b|\bat your earliest convenience\b|\bjust checking in\b",
    'hint': r"\b(?:waiting on|waiting for|blocked on|blocked by|depends on you|still need|is holding up|are holding up)\b",
    'other language': r"\b(bitte|kannst du|k(ö|oe)nnten Sie|k(ö|oe)nnen Sie|pouvez-vous|pourriez-vous|merci de|por favor|podr(í|i)as|puedes|potresti|per favore"
                      r"|puoi|potrebbe|potreste|pode|poderia|podes|kun je|kunt u|zou je|zou u)\b"
                      r"|\uff1f|\u0915\u0943\u092a\u092f\u093e|\u0915\u094d\u092f\u093e \u0906\u092a|\u3044\u305f\u3060\u3051\u307e\u3059\u304b|\u304a\u9858\u3044\u3067\u304d\u307e\u3059\u304b|\u304f\u3060\u3055\u3044",
}
ASKING = re.compile('|'.join(f'(?:{p})' for p in ASK_KINDS.values()), re.I)
# a deadline aimed at the reader is an ask unless the sentence is the writer's own promise ("I'll send you the file by Friday")
DEADLINE_FOR_YOU = re.compile(r"\b(you|your)\b[^.?!\n]{0,60}\bby ((mon|tues|wednes|thurs|fri|satur|sun)day|EOD|COB|end of (the )?(day|week|month)|tomorrow|today|noon|tonight)\b|\bASAP\b", re.I)
NOT_ASKING = re.compile(r"\bno (action|reply|response) (is )?(needed|required)\b|\bno need to (reply|respond|do anything)\b|\bnothing (is )?(needed|required) from you\b"
                        r"|\bFYI only\b|\bfor your information only\b|\bdon'?t need anything\b"
                        # a withdrawal or redirect asks nothing of the reader ("Please ask Bob instead", "never mind", "ignore my last mail")
                        r"|\bask \w+ instead\b|\bnever ?mind\b|\bno longer need|\b(ignore|disregard) my (last|earlier|previous)\b|\bscratch that\b"
                        # a sign-off offer or a rhetorical question asks nothing ("Let me know if you have any questions", "Can you believe it?")
                        r"|\blet me know if you have (any )?(questions|concerns)\b|\bfeel free to (reach out|ask)\b|\bcan you believe\b", re.I)


def own_text(text):
    """The writer's own words in a preview: everything before quoted older text."""
    text = str(text or '')
    cut = QUOTE_ANYWHERE.search(text)
    text = text[:cut.start()] if cut else text
    kept = []
    for line in text.splitlines():
        if QUOTE_START.match(line):
            break
        kept.append(line)
    return '\n'.join(kept)


# wording that names a due date or time, in English, German, Spanish and French. "yesterday" is left out, it is never a due date.
DATE_WORDS = re.compile(
    r"\b(mon|tues|wednes|thurs|fri|satur|sun)day\b|\b(today|tonight|tomorrow|EOD|COB|EOW|ASAP)\b"
    r"|\bend of (the )?(day|week|month|quarter|year)\b|\bmonth[- ]end\b|\b(next|this) (week|month)\b"
    r"|\b(jan(uary)?|feb(ruary)?|mar(ch)?|apr(il)?|may|june?|july?|aug(ust)?|sep(t(ember)?)?|oct(ober)?|nov(ember)?|dec(ember)?)\.? \d{1,2}\b"
    r"|\b\d{1,2}(st|nd|rd|th)?( of)? (jan(uary)?|feb(ruary)?|mar(ch)?|apr(il)?|may|june?|july?|aug(ust)?|sep(t(ember)?)?|oct(ober)?|nov(ember)?|dec(ember)?)\b"
    r"|\bthe \d{1,2}(st|nd|rd|th)\b|\b\d{1,2}/\d{1,2}\b|\b\d{1,2}(:\d{2})? ?(am|pm)\b|\b(in|within) (\d+|two|three|four|five|a few) (business )?(days|weeks)\b"
    r"|\b(montag|dienstag|mittwoch|donnerstag|freitag|lunes|martes|mi[eé]rcoles|jueves|viernes|lundi|mardi|mercredi|jeudi|vendredi)\b"
    # Italian, Portuguese, Dutch day words and today or tomorrow in the languages the ask check knows, then Hindi and Japanese
    r"|\b(luned[iì]|marted[iì]|mercoled[iì]|gioved[iì]|venerd[iì]|oggi|domani|segunda-feira|ter[cç]a-feira|quarta-feira|quinta-feira|sexta-feira"
    r"|hoje|amanh[aã]|maandag|dinsdag|woensdag|donderdag|vrijdag|vandaag|morgen|heute|demain|aujourd'hui|hoy|ma[nñ]ana)\b"
    r"|\u0906\u091c|\u0915\u0932|(\u0938\u094b\u092e|\u092e\u0902\u0917\u0932|\u092c\u0941\u0927|\u0917\u0941\u0930\u0941|\u0936\u0941\u0915\u094d\u0930)\u0935\u093e\u0930"
    r"|\u4eca\u65e5|\u660e\u65e5|[\u6708\u706b\u6c34\u6728\u91d1]\u66dc\u65e5", re.I)


# a sentence about something that already happened ("the migration finished on Sunday") names no due date
PAST_EVENT = re.compile(r"\b(finished|completed|happened|went|took place|was held|were held|was|were|last|yesterday|ago|earlier this)\b", re.I)
FUTURE_WORD = re.compile(r"\b(by|before|due|until|will|need|needs|please|can you|could you|deadline)\b", re.I)


def has_date(text):
    """True when one sentence of the writer's own words names a due date or time (DATE_WORDS), leaving out sentences that only
    report the past."""
    return any(DATE_WORDS.search(x) and not (PAST_EVENT.search(x) and not FUTURE_WORD.search(x)) for x in sentences(own_text(text)))


# a deadline tied to a meeting: "before the client call", "ahead of the design review", "for the all-hands", "at Monday's all-hands"
MEET_TYPES = (r"meeting|call|sync|review|standup|stand-up|all-hands|allhands|kickoff|kick-off|offsite|off-site|session|workshop|retro|"
              r"planning|demo|interview|lunch|briefing")
MEET_PHRASE = re.compile(
    r"\b(?:before|ahead of|prior to|for|at|after|during|in)\s+(the\s+|our\s+|my\s+|your\s+)?"
    r"((?:mon|tues|wednes|thurs|fri|satur|sun)day'?s\s+|tomorrow'?s\s+|today'?s\s+|next week'?s\s+)?"
    r"((?:[A-Za-z][\w-]*\s+){0,2}?(?:" + MEET_TYPES + r"))\b", re.I)
GENERIC_TITLE_WORDS = {'meeting', 'call', 'sync', 'review', 'session', 'team', 'weekly', 'internal', 'project', 'the', 'and', 'with', 'for', 'day', 'a',
                       'of', 'on', 'to', 'monthly', 'daily', 'quick', 'catch', 'up', 'chat'}


def words(text):
    return [w.replace('-', '') for w in re.findall(r"[a-z0-9][a-z0-9-]*", str(text or '').lower())]


def meeting_phrases(text):
    """The meeting names a writer ties something to, in order, lowercase ("client call", "design review"). A bare type word ("the sync",
    "Monday's all-hands") counts only after an article or a day, a phrase without any meeting word never counts."""
    out = []
    for m in MEET_PHRASE.finditer(own_text(text)):
        phrase = ' '.join(m.group(3).lower().split())
        if len(phrase.split()) == 1 and not (m.group(1) or m.group(2)):
            continue
        if phrase not in out:
            out.append(phrase)
    return out


WEAK_PREPOSITIONS = ('for', 'at', 'in', 'during', 'after')


def weak_phrases(text):
    """Meeting phrases led by for, at, in, during or after ("travel spend for the budget review"). They name a purpose as often as a
    deadline, so they only count when the calendar holds a matching meeting."""
    return [' '.join(m.group(3).lower().split()) for m in MEET_PHRASE.finditer(own_text(text))
            if m.group(0).split()[0].lower() in WEAK_PREPOSITIONS]


CAL_GLOBS = (os.path.join(WORKDIR, 'calendar_*.json'),)


def find_events(obj, out):
    """Every calendar-event-like object (a subject and a start with a dateTime), whatever the nesting of the saved result."""
    if isinstance(obj, dict):
        start = obj.get('start')
        if 'subject' in obj and isinstance(start, dict) and start.get('dateTime'):
            out.append(obj)
            return
        for v in obj.values():
            find_events(v, out)
    elif isinstance(obj, list):
        for v in obj:
            find_events(v, out)


def load_events(globs=None):
    """(events, files) from every saved Get calendar view result. The file name is not relied on (Glean saves calendar results in
    different folders), a file counts when it holds event-shaped objects. Cancelled events are left out, times stay in the
    returned local time as YYYY-MM-DDTHH:MM."""
    globs = globs or [g for g in os.environ.get('TRIAGE_CAL_GLOBS', os.pathsep.join(CAL_GLOBS)).split(os.pathsep) if g]
    paths = sorted({p for g in globs for p in glob.glob(g, recursive=True)}, key=lambda p: (os.path.getmtime(p), p))
    by_key, files = {}, []
    for path in paths:
        try:
            with open(path, encoding='utf-8') as fh:
                found = []
                find_events(json.load(fh), found)
        except (OSError, ValueError):
            continue
        if found:
            files.append(path)
        for e in found:
            title = str(e.get('subject') or '').strip()
            start = str((e.get('start') or {}).get('dateTime') or '')[:16]
            end = str((e.get('end') or {}).get('dateTime') or '')[:16]
            people = []
            for a in e.get('attendees') or []:
                if isinstance(a, dict):
                    em = a.get('emailAddress') if isinstance(a.get('emailAddress'), dict) else a
                    if str(em.get('address') or '').strip():
                        people.append(str(em['address']).strip().lower())
            by_key[(title.lower(), start)] = {
                'title': title, 'start': start, 'end': end, 'allDay': e.get('isAllDay') is True,
                'free': str(e.get('showAs') or '').lower() == 'free', 'attendees': people, 'link': https(e.get('webLink')),
                'cancelled': e.get('isCancelled') is True or title.lower().startswith(('canceled:', 'cancelled:'))}
    events = sorted((e for e in by_key.values() if not e['cancelled']), key=lambda e: (e['start'], e['title']))
    return events, files


def match_meetings(phrase, events):
    """The events whose title holds every word of the phrase (hyphens ignored)."""
    want = words(phrase)
    return [e for e in events if want and all(w in words(e['title']) for w in want)]


def busy(e):
    return not e['allDay'] and not e['free']


def clashes(e, events):
    return [o for o in events if o is not e and busy(e) and busy(o) and o['start'] < e['end'] and e['start'] < o['end']]


def back_to_back(e, events):
    return [o for o in events if o is not e and busy(e) and busy(o) and (o['start'] == e['end'] or o['end'] == e['start'])]


# a reply that only acknowledges ("Received, I'll look at it", "Thanks, noted", "On it") does not answer or close a request
ACK_ONLY = re.compile(r"^(?:hi|hello|thanks|thank you|received|noted|got it|ok(?:ay)?|sure|will do|on it|looking into it|acknowledged|will (?:check|look|revert|get back|review)"
                      r"|i(?:'ll| will) (?:look|check|revert|get back|review)(?: (?:at|into|on))?(?: it| this| that)?(?: (?:soon|shortly|today|tomorrow|by \w+))?"
                      r")\b", re.I)


ANSWER_WORD = re.compile(r"\b(approved|approve it|done|signed|attached|here is|here's|here are|confirmed|agreed|yes|no|sent|delivered|completed|works for me|looks good)\b", re.I)


ACTION_ASK = re.compile(r"\b(send|share|provide|deliver|forward|attach|upload|submit|email)\b", re.I)
PROMISE_ONLY = re.compile(r"^(?:(?:yes|yep|yeah|sure|ok(?:ay)?)\b[ ,.!]*)?(?:(?:i|we)(?:'ll| will)(?: (?:send|share|provide|do|check|try|get))?(?: it| this| that)?(?: (?:soon|shortly|today|tomorrow|by \w+))?)?[ .!]*$", re.I)
DISCLAIMER = re.compile(r"\b(this )?(electronic )?message is intended|confidential or privileged|originated from outside", re.I)


def promise_only(reply):
    """A short yes, or a yes with I will, with no number or attachment: a promise to do it, not the thing asked for."""
    words = DISCLAIMER.split(own_text(reply))[0].strip()
    return 0 < len(words) <= 40 and not re.search(r"\d|attach", words, re.I) and bool(PROMISE_ONLY.match(words))


def is_ack(text, request=None):
    """True when every sentence of the writer's own words only acknowledges, and there are at most three short sentences. A reply
    with an answer word ("Thanks, approved") is an answer. With the sent request, a short yes to a request to send something is
    only a promise, so it is an acknowledgement too."""
    if request and ACTION_ASK.search(str(request)) and promise_only(text):
        return True
    if ANSWER_WORD.search(own_text(text)):
        return False
    parts = [x.strip(' ,!') for x in re.split(r'[.!\n]+', own_text(text)) if x.strip(' ,!')]
    if len(parts) > 1 and re.fullmatch(r"[A-Z][a-z]+", parts[-1]):
        parts = parts[:-1]  # a one-word signature such as Alice
    parts = [x for x in parts if not re.fullmatch(r"(hi|hello|dear)\s+\w+,?", x, re.I)]
    return bool(parts) and len(parts) <= 3 and all(ACK_ONLY.match(x) and len(x) <= 40 for x in parts)


def sentences(text):
    return [s.strip() for s in re.split(r'(?<=[.!?])\s+|\n+', text) if s.strip()]


def asks_something(text):
    """True when one sentence of the writer's own words asks for something (ASK_KINDS, or a deadline aimed at the reader that is no promise).
    A sentence that says nothing is needed ("No action needed", "FYI only") never counts, the other sentences still do."""
    for s in sentences(own_text(text)):
        if NOT_ASKING.search(s):
            continue
        if ASKING.search(s) or (DEADLINE_FOR_YOU.search(s) and not PROMISE.search(s)):
            return True
    return False


def promise_sentences(text):
    """The promise sentences in one message preview, one item per promise. Quoted older text, negated promises ("I can't cover") and
    conditional promises ("I will if the budget clears") are left out, as Step 6C says."""
    return [s for s in sentences(own_text(text)) if PROMISE.search(s) and not NOT_A_PROMISE.search(s)]


def owner_name(mail, me):
    """The display name that goes with the owner's address in any recipient list, '' when none carries one."""
    for m in mail:
        for key in ('toRecipients', 'ccRecipients'):
            for p in m.get(key) or []:
                a = p.get('emailAddress') if isinstance(p, dict) else None
                if isinstance(a, dict) and str(a.get('address') or '').strip().lower() == me and str(a.get('name') or '').strip():
                    return str(a['name']).strip()
    return ''


def https(value):
    u = str(value or '').strip()
    return u if u.lower().startswith('https://') else ''


def older_promises(msgs, newest):
    """Promises in the earlier human mail of a thread ("Yes, I will." before someone else's "Yes"), the newest is read on its own."""
    return [p for m in sorted(msgs, key=when) if m is not newest and not is_automated(address(m.get('from')), m.get('subject'))
            for p in promise_sentences(m.get('bodyPreview'))]


def open_promises(msgs):
    """How many promises in the thread's human mail have no later message from the same person, so nothing shows them kept."""
    human = sorted((m for m in msgs if not is_automated(address(m.get('from')), m.get('subject'))), key=when)
    return sum(len(promise_sentences(m.get('bodyPreview'))) for i, m in enumerate(human)
               if not any(address(x.get('from')) == address(m.get('from')) for x in human[i + 1:]))


def older_promisers(msgs, newest):
    """The sender address of each older promise, in the order of older_promises."""
    return [address(m.get('from')) for m in sorted(msgs, key=when) if m is not newest and not is_automated(address(m.get('from')), m.get('subject'))
            for _ in promise_sentences(m.get('bodyPreview'))]


def triage(mail, today=None, read_days=7, bodies=None):
    me = owner(mail)
    mail = [m for m in mail if not own_brief(m, me)]
    inbound, sent = {}, {}
    for m in mail:
        (inbound if is_inbound(m, me) else sent).setdefault(str(m.get('conversationId')), []).append(m)
    rows = []
    all_names = display_names(mail)  # a thread may show a person only by address, another mail in the window gives the name
    for cid, msgs in inbound.items():
        newest = max(msgs, key=when)
        sent_times = [when(s) for s in sent.get(cid, [])]
        rows.append({
            'cid': cid,
            'subject': str(newest.get('subject') or ''),
            'from': address(newest.get('from')),
            'newest': when(newest),
            'count': len(msgs),
            'unread': newest.get('isRead') is not True,
            'categories': [c for c in (newest.get('categories') or []) if isinstance(c, str)],
            'importance': str(newest.get('importance') or 'normal'),
            'flag': (newest.get('flag') or {}).get('flagStatus') == 'flagged',
            'sentAfter': any(s > when(newest) for s in sent_times),
            'auto': is_automated(address(newest.get('from')), newest.get('subject')),
            'link': https(newest.get('webLink')),
            'promises': promise_sentences(newest.get('bodyPreview')) + older_promises(msgs, newest),
            'olderPromises': older_promises(msgs, newest),
            # who made each promise, so a row is never given to the newest sender by default
            'olderPromisers': older_promisers(msgs, newest),
            'promisers': [address(newest.get('from'))] * len(promise_sentences(newest.get('bodyPreview'))) + older_promisers(msgs, newest),
            'names': {a: n for a, n in all_names.items() if a in {address(m.get('from')) for m in msgs}},
            'openPromises': open_promises(msgs),
            # a promise such as "Yes, I will." takes its due from your request in the same thread
            # a reply in a thread where you asked something: its promises are made to you
            'answersRequest': any(asks_something(x.get('bodyPreview')) and when(x) < when(newest) for x in sent.get(cid, [])),
            'requestDated': any(has_date(x.get('bodyPreview')) for x in sent.get(cid, []) if asks_something(x.get('bodyPreview'))),
            'previewCut': len(str(newest.get('bodyPreview') or '')) >= 250,
            # the subject counts too, a request can sit only there ("Please approve PO 4471" with a body of details)
            'asks': asks_something(newest.get('bodyPreview')) or asks_something(norm_subject(newest.get('subject'))),
            'direct': not me or me in addresses(newest, 'toRecipients'),
            'dated': has_date(newest.get('bodyPreview')) or has_date(norm_subject(newest.get('subject'))),
            'meetPhrases': meeting_phrases(newest.get('bodyPreview')) or meeting_phrases(norm_subject(newest.get('subject'))),
            'meetWeak': weak_phrases(newest.get('bodyPreview')) + weak_phrases(norm_subject(newest.get('subject'))),
        })
        rows[-1]['ageDays'] = age_days(when(newest), today)
        rows[-1]['old'] = not rows[-1]['unread'] and rows[-1]['ageDays'] > read_days
    rows.sort(key=lambda r: (r['newest'], r['cid']), reverse=True)
    for r in rows:
        key = norm_subject(r['subject'])
        r['sameSubjectAs'] = sorted(o['cid'] for o in rows if o is not r and norm_subject(o['subject']) == key)
        # a duplicate is the same ask from the same person, a different sender with the same subject is its own ask
        r['sameSenderAs'] = sorted(o['cid'] for o in rows if o['cid'] in r['sameSubjectAs'] and o['from'] == r['from'])
    awaiting = []
    for cid, msgs in sent.items():
        newest = max(msgs, key=when)
        # every sent message that asks counts, a later follow up to one person must not hide the group request before it
        asking = sorted([m for m in msgs if asks_something(m.get('bodyPreview'))], key=when) or [newest]
        first = asking[0]
        to = list(dict.fromkeys(a for m in asking for a in addresses(m, 'toRecipients')))
        cc = [a for a in dict.fromkeys(a for m in asking for a in addresses(m, 'ccRecipients')) if a not in to]
        later = sorted((m for m in inbound.get(cid, []) if when(m) > when(first)), key=when)

        def request_for(reply):
            before = [m for m in asking if when(m) < when(reply)]
            return (before or asking)[-1].get('bodyPreview')
        thread_names = display_names(msgs + inbound.get(cid, []))
        awaiting.append({
            'cid': cid,
            'subject': str(first.get('subject') or ''),
            'to': to,
            'cc': cc,
            'sent': when(first),
            'names': {a: n for a, n in all_names.items() if a in to + cc or a in thread_names} | thread_names,
            'repliesAfter': [{'from': address(m.get('from')), 'received': when(m), 'ack': is_ack(m.get('bodyPreview'), request_for(m)),
                              'auto': is_automated(address(m.get('from')), m.get('subject'))} for m in later],
            'link': https(newest.get('webLink')),
            'promises': promise_sentences(newest.get('bodyPreview')),
            'asks': asks_something(newest.get('bodyPreview')),
        })
    awaiting.sort(key=lambda r: (r['sent'], r['cid']), reverse=True)
    result = {'conversations': rows, 'awaiting': awaiting, 'me_name': owner_name(mail, me)}
    apply_bodies(result, bodies or {})
    return result


def plain(text):
    """The text of a full body, HTML tags and entities removed."""
    text = re.sub(r'(?is)<(script|style)\b.*?</\1>', ' ', str(text or ''))
    text = re.sub(r'(?i)<br\s*/?>|</(p|div|li|tr|h\d)>', '\n', text)
    return html.unescape(re.sub(r'<[^>]+>', ' ', text))


def apply_bodies(result, bodies):
    """Use the full text the model saved (bodies.json, keyed by I or W label or by cid) instead of the preview for asks and promises.
    readFull marks the rows that have their full text."""
    for prefix, key in (('I', 'conversations'), ('W', 'awaiting')):
        for i, r in enumerate(result[key], 1):
            text = bodies.get(f'{prefix}{i}') or bodies.get(r['cid'])
            r['readFull'] = bool(str(text or '').strip())
            if r['readFull']:
                r['asks'] = asks_something(plain(text)) or ('from' in r and asks_something(norm_subject(r['subject'])))
                r['dated'] = has_date(plain(text)) or has_date(norm_subject(r['subject']))
                r['meetPhrases'] = meeting_phrases(plain(text)) or meeting_phrases(norm_subject(r['subject']))
                r['meetWeak'] = weak_phrases(plain(text)) + weak_phrases(norm_subject(r['subject']))
                r['promises'] = promise_sentences(plain(text)) + r.get('olderPromises', [])
                if 'from' in r:
                    r['promisers'] = [r['from']] * len(promise_sentences(plain(text))) + r.get('olderPromisers', [])


def load_bodies(path):
    """{label or cid: full text} from bodies.json, {} when the file is missing or not a JSON object of strings."""
    try:
        with open(path, encoding='utf-8') as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return {}
    return {str(k): v for k, v in data.items() if isinstance(v, str)} if isinstance(data, dict) else {}


def clean(value):
    return re.sub(r'\s+', ' ', str(value).replace('|', '/')).strip()


def promised_by(r):
    """' by Name, Name' for an inbound line with promises, one name per promise, so each commitment row names the right person."""
    who = [clean((r.get('names') or {}).get(a) or a) for a in r.get('promisers') or []]
    return (' by ' + ', '.join(who)) if any(a != r.get('from') for a in r.get('promisers') or []) else ''  # the sender is the default


def named(addrs, names):
    """Recipients for the table, with the display name a thread gives ("Sam Lee <sam@mail.example>"), so cards use the person's name."""
    return ','.join(f"{clean(names[a])} <{a}>" if names and names.get(a) else a for a in addrs) or '-'


def render(result, files):
    rows, awaiting = result['conversations'], result['awaiting']
    label = {r['cid']: f'I{i}' for i, r in enumerate(rows, 1)}
    lines = [f'files {files} conversations {len(rows)} awaiting {len(awaiting)}']
    for i, r in enumerate(rows, 1):
        same = ','.join(label[c] for c in r['sameSubjectAs']) or '-'
        cats = ','.join(r['categories']) or '-'
        lines.append('|'.join([
            f'I{i}', r['newest'], 'unread' if r['unread'] else 'read', r['from'] or '-', clean(r['subject']),
            f"msgs {r['count']}", r['importance'], 'flag' if r['flag'] else 'noflag',
            'sentafter' if r['sentAfter'] else 'nosent', f'cats {clean(cats)}', f'same {same}', 'auto' if r['auto'] else 'human', f"age {r['ageDays']}d", 'old' if r['old'] else 'new', 'cut' if r['previewCut'] and not r.get('readFull') else 'full', 'ask' if r['asks'] else 'noask', 'dated' if r['dated'] else 'nodate', f"promises {len(r['promises'])}{promised_by(r)}", f"cid {r['cid']}"]))
    for i, r in enumerate(awaiting, 1):
        replies = ','.join(f"{x['from'] or '-'}@{x['received']}{' auto' if x.get('auto') else ' ack' if x.get('ack') else ''}" for x in r['repliesAfter']) or '-'
        lines.append('|'.join([
            f'W{i}', r['sent'], f"to {named(r['to'], r.get('names'))}", f"cc {named(r['cc'], r.get('names'))}", clean(r['subject']),
            f'replies {replies}', 'ask' if r['asks'] else 'noask', f"promises {len(r['promises'])}", f"cid {r['cid']}"]))
    return lines


def option(args, name, default):
    return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else default


def main():
    pattern = os.environ.get('TRIAGE_MAIL_GLOB', MAIL_GLOB)
    files = len(glob.glob(pattern))
    if files == 0:
        print('files 0')
        return 0
    args = sys.argv[1:]
    try:
        today, read_days = option(args, '--today', None), int(option(args, '--read-days', 7))
        bodies = load_bodies(os.environ.get('TRIAGE_BODIES', BODIES))
        lines = render(triage(load_mail(pattern), today=today, read_days=read_days, bodies=bodies), files)
        for kind, n in unpaged(pattern):
            lines.insert(1, f'truncated {kind} {n}: this mail search has more results, search the next page with offset, run run_adapt.py and run the triage again')
        print('\n'.join(lines))
    except ValueError as e:
        print(f'error: --today needs YYYY-MM-DD and --read-days a whole number ({e})')
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
