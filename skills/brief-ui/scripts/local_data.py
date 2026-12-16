import argparse
import copy
import json
import os
import sys
import tempfile
import time


def path():
    return os.environ.get('BOARD_DATA') or os.path.join(os.path.expanduser('~'), '.claude', 'evince-email-triage', 'data.json')


def load():
    try:
        with open(path(), encoding='utf-8') as f:
            data = json.load(f)
    except FileNotFoundError:
        return {'ignored': [], 'drafts': []}
    return data if isinstance(data, dict) else {'ignored': [], 'drafts': []}


def save(data):
    target = path()
    folder = os.path.dirname(target)
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=folder, prefix='.data-', suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, target)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def save_draft(message_id, subject, body_html):
    data = load()
    earlier = [d for d in data.get('drafts', []) if d.get('messageId') == message_id]
    data['drafts'] = [d for d in data.get('drafts', []) if d.get('messageId') != message_id]
    data['drafts'].append({'messageId': message_id, 'subject': subject, 'bodyHtml': body_html,
                           'state': 'rewritten' if earlier else 'ready',
                           'revised': time.strftime('%Y-%m-%dT%H:%M:%S')})
    save(data)


def delete_draft(message_id):
    data = load()
    data['drafts'] = [d for d in data.get('drafts', []) if d.get('messageId') != message_id]
    save(data)


def clean(entries):
    """Trim each entry and drop blanks and repeats (case ignored), keeping the first spelling and the order."""
    seen, out = set(), []
    for e in entries or []:
        e = str(e).strip()
        if e and e.lower() not in seen:
            seen.add(e.lower())
            out.append(e)
    return out


def vip_lists():
    data = load()
    return clean(data.get('vipContacts')), clean(data.get('vipTopics'))


def set_vip(contacts=None, topics=None):
    """Replace the saved list that is given. A list left as None stays as it is."""
    data = load()
    if contacts is not None:
        data['vipContacts'] = clean(contacts)
    if topics is not None:
        data['vipTopics'] = clean(topics)
    save(data)


def add_vip(contacts=(), topics=()):
    have_c, have_t = vip_lists()
    set_vip(have_c + list(contacts), have_t + list(topics))


def remove_vip(contacts=(), topics=()):
    drop_c, drop_t = {str(x).strip().lower() for x in contacts}, {str(x).strip().lower() for x in topics}
    have_c, have_t = vip_lists()
    set_vip([x for x in have_c if x.lower() not in drop_c], [x for x in have_t if x.lower() not in drop_t])


def vip_line(contacts, topics):
    """The board's vipLine: one pill per entry, VIP: name or TOPIC: phrase, joined with a bar."""
    return ' | '.join([f'VIP: {c}' for c in contacts] + [f'TOPIC: {t}' for t in topics])


def apply_vip(board):
    """Give a board without a vipLine the saved lists. A vipLine the run wrote itself wins. Returns a new board when it fills one."""
    if not isinstance(board, dict) or str(board.get('vipLine') or '').strip():
        return board
    contacts, topics = vip_lists()
    if not contacts and not topics:
        return board
    out = copy.deepcopy(board)
    out['vipLine'], out['vipContacts'], out['vipTopics'] = vip_line(contacts, topics), contacts, topics
    return out


def main(argv):
    ap = argparse.ArgumentParser(prog='local_data.py', description='Saved VIP contacts and topics, kept in the local data file.')
    sub = ap.add_subparsers(dest='area', required=True)
    vip = sub.add_parser('vip')
    vsub = vip.add_subparsers(dest='cmd', required=True, metavar='show|set|add|remove')
    vsub.add_parser('show')
    for name in ('set', 'add', 'remove'):
        c = vsub.add_parser(name)
        c.add_argument('--contacts', default=None, help='comma separated names')
        c.add_argument('--topics', default=None, help='comma separated phrases')
    a = ap.parse_args(argv)
    split = lambda v: None if v is None else [x for x in v.split(',')]  # noqa: E731
    if a.cmd == 'show':
        contacts, topics = vip_lists()
        print(json.dumps({'contacts': contacts, 'topics': topics}, ensure_ascii=False))
        return 0
    contacts, topics = split(a.contacts), split(a.topics)
    if a.cmd == 'set':
        set_vip(contacts, topics)
    elif a.cmd == 'add':
        add_vip(contacts or [], topics or [])
    else:
        remove_vip(contacts or [], topics or [])
    contacts, topics = vip_lists()
    print(json.dumps({'contacts': contacts, 'topics': topics}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
