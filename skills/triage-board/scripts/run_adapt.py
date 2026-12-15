#!/usr/bin/env python3
"""Step 1 helper: saves the connector's mail search pages as the files triage.py and board_gate.py read.

Usage: python3 run_adapt.py search.json
search.json: {"inbox": [[page 1 results], [page 2 results]], "sent": [[...]], "moreInbox": false, "moreSent": false}
Each page is the raw result list of one outlook_email_search call. moreInbox or moreSent is true when the last page said more results exist.
Writes mail_NN.json page files into the run folder (TRIAGE_WORKDIR) and incomplete.json when a folder was not read to its end.
Files of an earlier run in the folder are removed first. Prints the number of messages kept. Exit 2 on unreadable input.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mail_adapter  # noqa: E402
import triage as t  # noqa: E402


def write(work, n, msgs):
    if msgs:
        with open(os.path.join(work, f'mail_{n:02d}.json'), 'w', encoding='utf-8') as fh:
            json.dump(msgs, fh)
        return n + 1
    return n


def main():
    try:
        with open(sys.argv[1], encoding='utf-8') as fh:
            data = json.load(fh)
        inbox_pages, sent_pages = list(data.get('inbox') or []), list(data.get('sent') or [])
    except (OSError, ValueError, IndexError, AttributeError, TypeError) as e:
        print(f'error: need a search.json path with inbox and sent page lists ({e})')
        return 2
    adapted = {(m['id'], 'receivedDateTime' not in m): m for m in mail_adapter.adapt(
        [r for p in inbox_pages for r in p], [r for p in sent_pages for r in p])}
    work = t.WORKDIR
    os.makedirs(work, exist_ok=True)
    for name in os.listdir(work):
        if name == 'incomplete.json' or (name.startswith('mail_') and name.endswith('.json')):
            os.remove(os.path.join(work, name))
    n, kept = 0, 0
    for page in inbox_pages:
        ids = [r.get('id') for r in page if isinstance(r, dict)]
        mine = [adapted[(i, False)] for i in ids if (i, False) in adapted]
        n = write(work, n, [m for m in mine if not m['isRead']])
        n = write(work, n, [m for m in mine if m['isRead']])
        kept += len(mine)
    for page in sent_pages:
        mine = [adapted[(r.get('id'), True)] for r in page if isinstance(r, dict) and (r.get('id'), True) in adapted]
        n = write(work, n, mine)
        kept += len(mine)
    incomplete = {}
    if data.get('moreInbox'):
        incomplete['unread'] = sum(len(p) for p in inbox_pages)
    if data.get('moreSent'):
        incomplete['sent'] = sum(len(p) for p in sent_pages)
    if incomplete:
        with open(os.path.join(work, 'incomplete.json'), 'w', encoding='utf-8') as fh:
            json.dump(incomplete, fh)
    print(f'messages {kept}' + (f' incomplete {",".join(sorted(incomplete))}' if incomplete else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main())
