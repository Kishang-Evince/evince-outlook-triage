#!/usr/bin/env python3
"""Turns Microsoft 365 connector search results into the message shape triage.py reads.

The connector search has no conversationId and, for received mail, no recipients. This builds a conversationId from the cleaned
subject plus who is on the thread: messages join one conversation when they share a cleaned subject and at least one other person.
Calendar replies (Accepted, Declined, Tentative) are dropped, they are not mail anyone has to answer.

Usage: adapt(inbox_results, sent_results) -> list of messages. Pass the raw result lists of the search tool, paging footers are ignored.
shortcut: grouping by subject and people, a renamed subject starts a new conversation, upgrade by reading the full message for uncertain threads.
"""
import hashlib
import re

CALENDAR_REPLY = re.compile(r'^\s*(accepted|declined|tentative|tentatively accepted)\s*:', re.I)


def norm_subject(value):
    return re.sub(r'^\s*((re|fw|fwd)\s*:\s*)+', '', str(value or ''), flags=re.I).strip().lower()


def _person(address, name=None):
    address = str(address or '').strip().lower()
    return {'emailAddress': {'address': address, 'name': str(name or address)}}


def _recipients(msg):
    named = msg.get('namedRecipients')
    if isinstance(named, list) and named:
        return [_person(p.get('address'), p.get('name')) for p in named if isinstance(p, dict) and p.get('address')]
    return [_person(a) for a in (msg.get('recipients') or []) if a]


def _one(msg, sent):
    out = {'id': msg.get('id'), 'subject': msg.get('subject') or '', 'from': _person(msg.get('sender'), msg.get('senderName')),
           'toRecipients': _recipients(msg), 'bodyPreview': msg.get('summary') or '', 'isRead': bool(msg.get('isRead')),
           'importance': msg.get('importance'), 'webLink': msg.get('webLink'), 'hasAttachments': bool(msg.get('hasAttachments'))}
    if sent:
        out['sentDateTime'] = msg.get('sentDateTime') or msg.get('receivedDateTime')
    else:
        out['receivedDateTime'] = msg.get('receivedDateTime')
    return out


def _people(m, sent):
    """Addresses that tie a message to a thread: the sender of received mail, the recipients of sent mail."""
    if sent:
        return {p['emailAddress']['address'] for p in m['toRecipients']} - {m['from']['emailAddress']['address']}
    return {m['from']['emailAddress']['address']}


def adapt(inbox, sent):
    seen, msgs = set(), []
    for results, is_sent in ((inbox, False), (sent, True)):
        for r in results or []:
            if not isinstance(r, dict) or not r.get('id') or (r['id'], is_sent) in seen or CALENDAR_REPLY.match(str(r.get('subject') or '')):
                continue
            seen.add((r['id'], is_sent))
            m = _one(r, is_sent)
            msgs.append((m, norm_subject(m['subject']), _people(m, is_sent)))
    parent = list(range(len(msgs)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(msgs)):
        for j in range(i):
            if msgs[i][1] == msgs[j][1] and msgs[i][2] & msgs[j][2]:
                parent[find(i)] = find(j)
    groups = {}
    for i, (_, subject, people) in enumerate(msgs):
        g = groups.setdefault(find(i), [subject, set()])
        g[1] |= people
    for i, (m, _, _) in enumerate(msgs):
        subject, people = groups[find(i)]
        m['conversationId'] = hashlib.sha1((subject + '|' + ','.join(sorted(people))).encode('utf-8')).hexdigest()[:20]
    return [m for m, _, _ in msgs]
