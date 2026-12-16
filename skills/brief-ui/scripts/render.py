#!/usr/bin/env python3
"""Unified Outlook action board renderer.

Usage: python3 render.py <board.json> <out.html> --mode email|chat [--view-only] [--design phases] [--ignore N[,N] | --undo N]
Writes the HTML file (UTF-8), prints one line of JSON with the counts, exits 0.
A structural error prints "error: <path>: <message>" to stderr and exits 2.

email mode is the email-safe brief (no JavaScript, iframe, form or button): header, KPI tiles, cards with an Open in Outlook link.
chat mode is the interactive canvas board in the same design: KPI tiles that jump to a section, a sticky toolbar with Select all
and Ignore selected, a Select box, Open in Outlook and Ignore on every card, and a grid of ignored items with Undo.
--ignore N[,N] takes those cards out of board.json, --undo N puts an ignored item back, both rewrite board.json.
The buttons send a chat message through GleanBridge.postMessage, nothing else.
"""
import copy
import glob
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chat_ui  # noqa: E402
import components as co  # noqa: E402
import drafts as dr  # noqa: E402
import apply_ignored  # noqa: E402
import local_data  # noqa: E402
import phases_ui  # noqa: E402
import email_ui  # noqa: E402

NEW_REPLY = 'New reply since ignored.'
IGNORED = 'Brief: Ignored'
WORKDIR = os.environ.get('TRIAGE_WORKDIR', 'triage_work')  # the run folder
MAIL_GLOB = os.path.join(WORKDIR, 'drafts_*.json')  # draft lists, only used once drafts exist (write access)
GATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'triage-board', 'scripts', 'board_gate.py')

# ---- chat data ops (ported from board-widget) ---------------------------

def has(value):
    return bool(co.text(value).strip())


def local_items(data, key):
    value = data.get(key, [])
    if not isinstance(value, list):
        raise co.StructuralError(key, 'must be a list')
    for i, item in enumerate(value):
        if not isinstance(item, dict):
            raise co.StructuralError(f'{key}[{i}]', 'must be an object')
    return value


def hidden_count(data):
    h = data.get('hidden', 0)
    if isinstance(h, bool) or not isinstance(h, int) or h < 0:
        raise co.StructuralError('hidden', 'must be a whole number, 0 or more')
    return h


def ignored_rows(data):
    ig = data.get('ignored', [])
    if not isinstance(ig, list):
        raise co.StructuralError('ignored', 'must be a list')
    for i, x in enumerate(ig):
        if not isinstance(x, dict) or not has(x.get('n')) or not has(x.get('subject')):
            raise co.StructuralError(f'ignored[{i}]', 'needs n and subject')
    return ig


def numbered(data):
    out, n = [], 0
    for key, _, _ in co.SECTIONS:
        for i, c in enumerate(local_items(data, key)):
            n += 1
            out.append((n, key, i, c))
    return out


def write_json_atomic(path, data):
    """Write data as JSON beside path, then swap it in with one rename, so a reader never sees half a file and a failed write
    leaves the old file and no temp file behind."""
    tmp = f'{path}.{os.getpid()}.tmp'
    try:
        with open(tmp, 'w', encoding='utf-8', newline='') as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def prepare(data):
    """The steps every board goes through before it is drawn or changed: join people, mark VIP and topics, order the cards."""
    return co.order_cards(co.mark_vip_topics(co.join_people(local_data.apply_vip(data))))


def apply_ignore(data, ns):
    """Remove the cards numbered ns. Distinct cards each become their own "ignored" row (grouped by subject,
    so duplicate cards of one item still share a row). Numbers with no card are skipped and returned in missing."""
    data = copy.deepcopy(data)
    by_n = {n: (key, i, c) for n, key, i, c in numbered(data)}
    uniq = sorted(set(ns))
    valid = [n for n in uniq if n in by_n]
    missing = [n for n in uniq if n not in by_n]
    if not valid:
        raise co.StructuralError('ignore', 'no card ' + ', '.join(str(n) for n in missing))
    removed = [by_n[n] for n in valid]
    for key, i, _ in reversed(removed):
        del data[key][i]
    count = len(ignored_rows(data))
    rows = data.get('ignored', [])
    groups, order = {}, []
    for key, i, c in removed:
        subj = co.text(c.get('subject'))
        if subj not in groups:
            groups[subj] = []
            order.append(subj)
        groups[subj].append((key, i, c))
    for subj in order:
        count += 1
        rows.append({'n': count, 'subject': subj, 'cards': [{'section': k, 'index': i, 'card': c} for k, i, c in groups[subj]]})
    data['ignored'] = rows
    data['hidden'] = hidden_count(data) + len(removed)
    return data, missing


def apply_undo(data, ns):
    """Put the ignored rows numbered ns back in their places, renumber the rows that stay, lower hidden by the cards restored.
    A number with no row is skipped and returned in missing."""
    data = copy.deepcopy(data)
    rows = ignored_rows(data)
    wanted = {str(n) for n in ns}
    restore = [x for x in rows if co.text(x.get('n')) in wanted]
    missing = sorted(n for n in set(ns) if str(n) not in {co.text(x.get('n')) for x in rows})
    if not restore:
        raise co.StructuralError('undo', 'no ignored item ' + ', '.join(str(n) for n in missing))
    saved = []
    for x in restore:
        if not x.get('cards'):
            raise co.StructuralError('undo', f'ignored item {x.get("n")} has no saved cards')
        saved += x['cards']
    rows[:] = [x for x in rows if co.text(x.get('n')) not in wanted]
    for r in sorted(saved, key=lambda r: r['index']):
        lst = data.setdefault(r['section'], [])
        lst.insert(min(r['index'], len(lst)), r['card'])
    for k, x in enumerate(rows, start=1):
        x['n'] = k
    data['hidden'] = max(0, hidden_count(data) - len(saved))
    return data, missing


def parse_numbers(value, label, single=False):
    try:
        ns = [int(x) for x in value.split(',')]
    except ValueError:
        ns = []
    if not ns or any(n < 1 for n in ns) or (single and len(ns) != 1):
        raise co.StructuralError(label, 'needs one whole number like 1' if single else 'needs whole numbers like 1 or 1,2')
    return ns


# ---- chat mail marks (ported from board-widget) -------------------------

def find_messages(obj, out):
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
            with open(path, encoding='utf-8') as f:
                found = []
                find_messages(json.load(f), found)
        except (OSError, ValueError):
            continue
        for m in found:
            by_key[m.get('id') or (m.get('conversationId'), m.get('receivedDateTime'), m.get('sentDateTime'))] = m
    return list(by_key.values())


def mail_glob():
    return os.environ.get('BOARD_WIDGET_MAIL_GLOB', MAIL_GLOB)


def mail_time(m):
    return co.text(m.get('receivedDateTime') or m.get('sentDateTime'))


def is_marked(m):
    cats = m.get('categories')
    return isinstance(cats, list) and IGNORED in cats


def norm_subject(value):
    return re.sub(r'^\s*((re|fw|fwd)\s*:\s*)+', '', co.text(value), flags=re.I).strip().lower()


def sender(m):
    f = m.get('from')
    a = f.get('emailAddress') if isinstance(f, dict) else None
    return co.text(a.get('address') if isinstance(a, dict) else '').strip().lower()


def infer_messages(card, by_cid, by_subject):
    cids = by_subject.get(norm_subject(card.get('subject')))
    if not cids:
        return None
    if has(card.get('email')):
        who = co.text(card.get('email')).strip().lower()
        mine = [c for c in cids if any(sender(m) == who for m in by_cid[c])]
        cids = mine or cids
    return by_cid[next(iter(cids))] if len(cids) == 1 else None


def apply_marks(data, mail):
    data = copy.deepcopy(data)
    by_cid, by_subject = {}, {}
    for m in mail:
        cid = co.text(m.get('conversationId'))
        by_cid.setdefault(cid, []).append(m)
        by_subject.setdefault(norm_subject(m.get('subject')), set()).add(cid)
    labeled = dropped = 0
    for key, _, _ in co.SECTIONS:
        kept = []
        for c in local_items(data, key):
            msgs = by_cid.get(co.text(c.get('cid'))) if has(c.get('cid')) else infer_messages(c, by_cid, by_subject)
            if msgs:
                newest = max(msgs, key=mail_time)
                if is_marked(newest):
                    dropped += 1
                    continue
                if any(is_marked(m) for m in msgs if m is not newest) and NEW_REPLY not in co.text(c.get('why')):
                    c['why'] = (co.text(c.get('why')).rstrip() + ' ' if has(c.get('why')) else '') + NEW_REPLY
                    labeled += 1
                if not co.https_link(c.get('link')) and co.https_link(newest.get('webLink')):
                    c['link'] = co.https_link(newest.get('webLink'))
            kept.append(c)
        if key in data:
            data[key] = kept
    if dropped:
        data['hidden'] = hidden_count(data) + dropped
    return data, labeled, dropped


# ---- rendering ----------------------------------------------------------

def left_out(data, cards, reason):
    """Move cards the page will not show into the list "Left out of this brief", so nothing the gate counted disappears."""
    if cards:
        rows = data.get('excluded') if isinstance(data.get('excluded'), list) else []
        data['excluded'] = rows + [{'subject': c.get('subject'), 'from': c.get('person') or c.get('recipients'), 'code': 'LATER',
                                    'reason': reason, 'link': c.get('link')} for c in cards]


def build_ctx(data):
    """The plain values both pages need, from a checked board."""
    lists, commit_rows, meet, notes = co.check(data)
    as_of = data.get('asOf')
    answered = [c for c in lists['waiting'] if re.search(r'\bwaiting:\s*none\b', co.text(c.get('responses')), re.I)]
    if answered:  # every recipient replied, the request is closed (Step 2B), never a Waiting on others card
        left_out(data, answered, 'every recipient replied')
        lists = dict(lists, waiting=[c for c in lists['waiting'] if c not in answered])
    for c in lists['waiting']:  # the card is the request, a Re: or Fwd: comes from a reply subject
        c['subject'] = re.sub(r'^\s*((re|fw|fwd)\s*:\s*)+', '', co.text(c.get('subject')), flags=re.I)
    hide = set(data.get('hide') or []) if isinstance(data.get('hide'), list) else set()
    for k in ('waitingYou', 'waiting', 'review'):  # a SHOW_ setting of no, Must do is never hidden
        if k in hide:
            left_out(data, lists[k], 'section hidden by a SHOW_ setting')
            lists = dict(lists, **{k: []})
    if 'commitments' in hide:
        commit_rows = {'mine': [], 'others': []}
    n, sections, numbers = 0, [], []
    for key, title, tone in co.SECTIONS:
        items = []
        for c in lists[key]:
            n += 1
            numbers.append({'n': n, 'subject': co.text(c.get('subject')), 'section': key})
            items.append((n, co.view_of(key, c, as_of)))
        sections.append((key, title, tone, items))
    open_rows = lambda rows: [r for r in rows if co.text(r.get('status')).strip().lower() != 'completed']  # Step 6D drops a fulfilled promise
    commit = [co.commit_view(r, 'mine') for r in open_rows(commit_rows['mine'])] + [co.commit_view(r, 'others') for r in open_rows(commit_rows['others'])]
    links = {co.text(c.get('subject')).strip().lower(): co.https_link(c.get('link')) for key, _, _ in co.SECTIONS for c in lists[key] if co.https_link(c.get('link'))}
    links.update({co.text(r.get('what')).strip().lower(): co.https_link(r.get('link')) for k in ('mine', 'others') for r in commit_rows[k] if co.https_link(r.get('link'))})
    meet_views = co.meeting_views(meet, as_of, links, co.saved_entries(data)[1]) if meet else []
    empty = n == 0 and not commit and not meet_views
    return {'as_of': co.text(as_of), 'vip': co.vip_pills(data.get('vipLine')),
            'kpis': co.kpis(data, lists, commit, None if not isinstance(data.get('meetings'), dict) else meet_views), 'sections': sections, 'commit': commit, 'meet': meet_views,
            'notes': notes, 'summary': re.sub(r'(\d+) noise\b', r'\1 with no ask or left for later', co.text(data.get('summary'))) if co.show_left_out(data) else '', 'live_link': co.run_link(data), 'empty': empty, 'excluded': co.excluded_views(data), 'show_left_out': co.show_left_out(data), 'total': n, 'numbers': numbers,
            'empty_text': 'Inbox is clear.',
            'drafts_on': any(v.get('draft') for _, _, _, items in sections for _, v in items)}


def summary_of(c, extra):
    s = {'cards': c['total'], 'sections': {k: len(items) for k, _, _, items in c['sections']},
         'commitment_rows': len(c['commit']), 'meeting_cards': len(c['meet']), 'excluded': len(c['excluded']),
         'kpis': [{'label': t['label'], 'value': t['value']} for t in c['kpis']]}
    s.update(extra)
    return s


def render_email(data):
    c = build_ctx(data)
    html = email_ui.page(c)
    return html, summary_of(c, {'bytes': len(html.encode('utf-8'))})


def render_chat(data, mail=None):
    co.check(data)
    data, labeled, dropped = apply_marks(data, load_mail(mail_glob()) if mail is None else mail)
    c = build_ctx(data)
    c['ignored'] = ignored_rows(data)
    c['hidden'] = hidden_count(data)
    html = chat_ui.page(c)
    return html, summary_of(c, {'ignored': len(c['ignored']), 'hidden': c['hidden'], 'labeled': labeled, 'dropped': dropped,
                                'buttons': c['total'] + len(c['ignored']), 'numbers': c['numbers'], 'bytes': len(html.encode('utf-8'))})


# ---- CLI ----------------------------------------------------------------

def render(data, mode):
    if mode == 'email':
        return render_email(data)
    if mode == 'chat':
        return render_chat(data)
    raise co.StructuralError('mode-arg', f'unknown --mode {mode}')


def gate_refusal(board_path):
    """The text of the completeness gate when it refuses the board (exit code 1), else ''. A missing gate or any other result lets the board be drawn.
    shortcut: the gate lives in another skill of the agent, when that skill is absent nothing is checked."""
    gate = os.environ.get('BOARD_WIDGET_GATE', GATE)
    if not os.path.isfile(gate):
        return ''
    try:
        proc = subprocess.run([sys.executable, gate], capture_output=True, text=True, timeout=300, env=dict(os.environ, BOARD_GATE_BOARD=board_path))
    except (OSError, subprocess.SubprocessError):
        return ''
    return proc.stdout.strip() if proc.returncode == 1 else ''


# View-only pages (no write access to the mailbox): hide Select, Ignore, Re-write and the Ignored grid. Tiles and links still work.
VIEW_ONLY_CSS = '<style>.toolbar,.strip .chk,[data-act],#ign,.fbrow,#nobridge{display:none!important}.strip:not(:has(a)){display:none}</style>'
VIEW_ONLY_NOTE = '<p class="line vo">View only. Ignore, Undo and draft Re-write need write access and are not available yet.</p>'


def main(argv):
    args = argv[1:]
    mode = 'email'
    view_only = False
    design = ''
    op = opval = None
    positional = []
    i = 0
    while i < len(args):
        a = args[i]
        if a == '--mode':
            if i + 1 < len(args):
                mode = args[i + 1]
            i += 2
            continue
        if a == '--view-only':
            view_only = True
            i += 1
            continue
        if a == '--design':
            if i + 1 < len(args):
                design = args[i + 1]
            i += 2
            continue
        if a == '--existing-drafts':
            op, opval = 'existing-drafts', ''
            i += 1
            continue
        if a in ('--ignore', '--undo', '--redo', '--show-drafts', '--drop-drafts'):
            op = a[2:]
            opval = args[i + 1] if i + 1 < len(args) else ''
            i += 2
            continue
        positional.append(a)
        i += 1
    if len(positional) != 2:
        if op in ('show-drafts', 'existing-drafts') and len(positional) == 1:
            positional.append('')
            mode = 'chat'
        else:
            print('usage: render.py <board.json> <out.html> --mode email|chat [--ignore N[,N] | --undo N | --redo texts.json | --drop-drafts N[,N]]\n'
                  '       render.py <board.json> --show-drafts N[,N]\n'
                  '       render.py <board.json> --existing-drafts', file=sys.stderr)
            return 2
    source, target = positional
    if op in ('show-drafts', 'existing-drafts'):
        mode = 'chat'
    if mode == 'chat' and not op:
        refusal = gate_refusal(source)
        if refusal:
            print(refusal)
            print('The board was not drawn. Fix the rows above in board.json and classified.json, then run this command again.')
            return 3
    filled = False
    try:
        with open(source, encoding='utf-8') as f:
            data = json.load(f)
        if isinstance(data, dict) and not co.text(data.get('asOf')).strip():
            data['asOf'] = co.today_str()
        if isinstance(data, dict) and data.get('gate') == 'refused':
            # the completeness gate refused this board: never draw or mail it, the agent must fix the rows and run the gate again
            print('The board check refused this board, so it was not drawn and must not be sent:')
            print(co.text(data.get('gateRefusal')))
            return 3
        data = prepare(data)
        if mode == 'chat' and not op and isinstance(data, dict) and co.greeting_cards(data):
            for key, subject in co.greeting_cards(data):
                print(f'ask is a greeting|{key}|{subject}')
            print('The board was not drawn. These asks are only a greeting copied from the top of the email. Write the request itself in ask '
                  '(asked for a sent request) as one short sentence in your own words, then run this command again.')
            return 3
        if mode == 'chat':
            mail = load_mail(mail_glob())
            before = copy.deepcopy(data)
            data, labeled, dropped = apply_marks(data, mail)
            dr.attach(data, dr.load_drafts(mail_glob()), mail)
            filled = data != before
            if op == 'existing-drafts':
                data = before  # list only, the board on screen is left as it is
                rows, ambiguous = dr.existing(copy.deepcopy(data), dr.load_drafts(mail_glob()), mail)
                for row in rows:
                    print(json.dumps(row, ensure_ascii=False))
                print(json.dumps({'ambiguousDrafts': ambiguous}))
                return 0
            if op == 'show-drafts':
                for row in dr.show(data, parse_numbers(opval, 'show-drafts')):
                    print(json.dumps(row, ensure_ascii=False))
                if filled:
                    write_json_atomic(source, data)
                return 0
            if op == 'ignore':
                data, missing = apply_ignore(data, parse_numbers(opval, 'ignore'))
                if missing:
                    print('note: no card ' + ', '.join(str(n) for n in missing), file=sys.stderr)
            elif op == 'redo':
                with open(opval, encoding='utf-8') as f:
                    texts = json.load(f)
                if not isinstance(texts, dict) or not texts:
                    raise co.StructuralError('redo', 'needs a JSON object of card number to new text, like {"2": "Hi Bob,..."}')
                data, missing = dr.apply_redo(data, texts)
                if missing:
                    print('note: no draft on card ' + ', '.join(str(n) for n in missing), file=sys.stderr)
            elif op == 'drop-drafts':
                data, missing = dr.drop(data, parse_numbers(opval, 'drop-drafts'))
                if missing:
                    print('note: no draft on card ' + ', '.join(str(n) for n in missing), file=sys.stderr)
            elif op == 'undo':
                data, missing = apply_undo(data, parse_numbers(opval, 'undo'))
                if missing:
                    print('note: no ignored item ' + ', '.join(str(n) for n in missing), file=sys.stderr)
            html, summary = render_chat(data, mail=[])
            summary['labeled'], summary['dropped'] = labeled, dropped
        elif mode == 'email':
            html, summary = render_email(data)
        else:
            raise co.StructuralError('mode-arg', f'unknown --mode {mode}')
    except (OSError, ValueError) as e:
        print(f'error: {source}: {e}', file=sys.stderr)
        return 2
    except co.StructuralError as e:
        print(f'error: {e}', file=sys.stderr)
        return 2
    if design == 'phases' and mode == 'chat':
        html = phases_ui.render(apply_ignored.apply(data, local_data.load().get('ignored', [])))  # light phases page, read only, has its own view-only note
    elif view_only and mode == 'chat':
        html = html.replace('</head>', VIEW_ONLY_CSS + '</head>', 1).replace('</header>', '</header>' + VIEW_ONLY_NOTE, 1)
    os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
    with open(target, 'w', encoding='utf-8', newline='') as f:
        f.write(html)
    if mode == 'chat' and (op or filled or summary.get('labeled') or summary.get('dropped')):
        write_json_atomic(source, data)
    print(json.dumps(summary, ensure_ascii=False, separators=(',', ':')))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
