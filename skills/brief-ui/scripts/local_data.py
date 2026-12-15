import json
import os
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
    data['drafts'] = [d for d in data.get('drafts', []) if d.get('messageId') != message_id]
    data['drafts'].append({'messageId': message_id, 'subject': subject, 'bodyHtml': body_html,
                           'revised': time.strftime('%Y-%m-%dT%H:%M:%S')})
    save(data)


def delete_draft(message_id):
    data = load()
    data['drafts'] = [d for d in data.get('drafts', []) if d.get('messageId') != message_id]
    save(data)


def log_action(action, cids):
    data = load()
    data.setdefault('undoStack', []).append({'action': action, 'cids': cids, 'timestamp': time.strftime('%Y-%m-%dT%H:%M:%S')})
    save(data)


def change_list(key, value, add):
    data = load()
    items = [x for x in data.get(key, []) if x != value]
    if add:
        items.append(value)
    data[key] = items
    save(data)


def set_style(text):
    data = load()
    data['writingStyle'] = text
    save(data)
