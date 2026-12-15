#!/usr/bin/env python3
"""A small local server for the board page, so Ignore and Undo work with one click in Claude Code.

make_server(workdir, token) serves the board in workdir/board.json on 127.0.0.1 and writes every change back to that file,
the same file the typed commands use. Routes: GET / (the page, needs ?t=token), GET /state, POST /ignore, POST /undo, POST /quit.
Writes need the X-Board-Token header, a local Host and Origin, a body under 4096 bytes and the current rev (a hash of the file),
so a stale page cannot ignore the wrong card. Standard library only.
"""
import argparse
import hashlib
import hmac
import json
import os
import secrets
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import apply_ignored
import components as co
import local_data
import phases_ui
import render as rd

MAX_BODY = 4096
MAX_DRAFT_BODY = 32 * 1024


def rev_of(raw):
    return hashlib.sha256(raw).hexdigest()[:12]


def current_rev(raw):
    try:
        with open(local_data.path(), 'rb') as f:
            local = f.read()
    except FileNotFoundError:
        local = b''
    return rev_of(raw + local)


def view_of(data):
    entries = local_data.load().get('ignored', [])
    return apply_ignored.apply(rd.prepare(data), entries), entries


def ignore_numbers(view, entries, ns):
    cards, n = {}, 0
    for key in apply_ignored.KEYS:
        for c in view.get(key, []):
            n += 1
            cards[n] = c
    valid = [x for x in ns if x in cards]
    if not valid:
        raise co.StructuralError('ignore', 'no card ' + ', '.join(str(x) for x in ns))
    out, seen = list(entries), {e.get('cid') for e in entries}
    for x in valid:
        c = cards[x]
        cid = c.get('cid')
        if not cid:
            raise co.StructuralError('ignore', f'card {x} has no id, so it cannot be ignored')
        if cid in seen:
            continue
        seen.add(cid)
        out.append({'cid': cid, 'subject': c.get('subject') or '', 'ignoredAt': time.strftime('%Y-%m-%dT%H:%M:%S')})
    return out, [x for x in ns if x not in cards]


def undo_numbers(entries, ns):
    valid = {x for x in ns if 1 <= x <= len(entries)}
    if not valid:
        raise co.StructuralError('undo', 'no ignored item ' + ', '.join(str(x) for x in ns))
    return [e for i, e in enumerate(entries, 1) if i not in valid], [x for x in ns if x not in valid]


def make_server(workdir, token, host='127.0.0.1', port=0):
    lock = threading.Lock()
    board_path = os.path.join(workdir, 'board.json')

    class Handler(BaseHTTPRequestHandler):
        server_version = 'BoardServer'

        def log_message(self, *args):
            pass

        def send_body(self, status, body, ctype):
            data = body.encode('utf-8') if isinstance(body, str) else body
            self.send_response(status)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(data)

        def send_json(self, status, obj):
            self.send_body(status, json.dumps(obj, ensure_ascii=False), 'application/json; charset=utf-8')

        def fail(self, status, message):
            self.send_json(status, {'ok': False, 'error': message})

        def is_local(self):
            port_now = self.server.server_address[1]
            hosts = {f'127.0.0.1:{port_now}', f'localhost:{port_now}'}
            if self.headers.get('Host', '') not in hosts:
                return False
            origin = self.headers.get('Origin')
            return origin is None or origin in {f'http://{h}' for h in hosts}

        def has_token(self, query):
            given = self.headers.get('X-Board-Token') or (query.get('t') or [''])[0]
            return hmac.compare_digest(given.encode(), token.encode())

        def load(self):
            """The board file as (raw bytes, data), or None after sending the error."""
            try:
                with open(board_path, 'rb') as f:
                    raw = f.read()
            except FileNotFoundError:
                self.fail(404, 'board.json was not found in the run folder')
                return None
            try:
                data = json.loads(raw)
            except ValueError as e:
                self.fail(500, f'board.json is not valid JSON: {e}')
                return None
            if not isinstance(data, dict):
                self.fail(500, 'board.json must hold one JSON object')
                return None
            if data.get('gate') == 'refused':
                self.fail(422, 'The board check refused this board, so it is not shown')
                return None
            return raw, data

        def do_GET(self):
            self.server.last_request = time.time()
            try:
                self.handle_get()
            except Exception as e:
                self.fail_unexpected(e)

        def do_POST(self):
            self.server.last_request = time.time()
            try:
                self.handle_post()
            except Exception as e:
                self.fail_unexpected(e)

        def fail_unexpected(self, e):
            try:
                self.fail(500, f'The board could not be drawn or saved: {type(e).__name__}: {e}')
            except OSError:
                pass

        def handle_get(self):
            url = urlparse(self.path)
            query = parse_qs(url.query)
            if not self.is_local() or not self.has_token(query):
                return self.fail(403, 'forbidden')
            if url.path not in ('/', '/state'):
                return self.fail(404, 'not found')
            loaded = self.load()
            if loaded is None:
                return
            raw, data = loaded
            try:
                view, _ = view_of(data)
                if url.path == '/state':
                    return self.send_json(200, {'ignored': view['ignored'], 'rev': current_rev(raw)})
                page = phases_ui.render({**view, 'drafts': local_data.load().get('drafts', [])},
                                        interactive=True, token=token, rev=current_rev(raw))
            except co.StructuralError as e:
                return self.fail(400, str(e))
            self.send_body(200, page, 'text/html; charset=utf-8')

        def handle_draft(self, path, req):
            if not isinstance(req, dict):
                return self.fail(400, 'body must be a JSON object')
            message_id = req.get('messageId')
            if not isinstance(message_id, str) or not message_id.strip():
                return self.fail(400, 'messageId must be text')
            if path == '/draft/delete':
                with lock:
                    local_data.delete_draft(message_id)
                return self.send_json(200, {'ok': True})
            subject, body_html = req.get('subject'), req.get('bodyHtml')
            if not isinstance(subject, str) or not isinstance(body_html, str) or not body_html.strip():
                return self.fail(400, 'subject and bodyHtml must be text, and the body must not be empty')
            if len(body_html) > MAX_DRAFT_BODY:
                return self.fail(413, 'draft body too large')
            with lock:
                local_data.save_draft(message_id, subject, body_html)
            self.send_json(200, {'ok': True})

        def handle_post(self):
            path = urlparse(self.path).path
            if not self.is_local() or not self.has_token({}):
                return self.fail(403, 'forbidden')
            if path not in ('/ignore', '/undo', '/quit', '/draft', '/draft/delete'):
                return self.fail(404, 'not found')
            try:
                length = int(self.headers.get('Content-Length') or 0)
            except ValueError:
                return self.fail(400, 'bad Content-Length')
            if length < 0:
                return self.fail(400, 'bad Content-Length')
            limit = MAX_DRAFT_BODY + MAX_BODY if path.startswith('/draft') else MAX_BODY
            if length > limit:
                return self.fail(413, 'request too large')
            body = self.rfile.read(length) if length else b''
            if path == '/quit':
                self.send_json(200, {'ok': True})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return
            try:
                req = json.loads(body)
            except ValueError:
                return self.fail(400, 'body must be JSON')
            if path.startswith('/draft'):
                return self.handle_draft(path, req)
            nums = req.get('numbers') if isinstance(req, dict) else None
            if (not isinstance(nums, list) or not nums
                    or any(isinstance(n, bool) or not isinstance(n, int) or n < 1 for n in nums)):
                return self.fail(400, 'numbers must be a list of whole card numbers, 1 or more')
            with lock:
                loaded = self.load()
                if loaded is None:
                    return
                raw, data = loaded
                if req.get('rev') != current_rev(raw):
                    return self.fail(409, 'the board changed, reload the page')
                try:
                    view, entries = view_of(data)
                    if path == '/ignore':
                        entries, missing = ignore_numbers(view, entries, sorted(set(nums)))
                    else:
                        entries, missing = undo_numbers(entries, sorted(set(nums)))
                except co.StructuralError as e:
                    return self.fail(400, str(e))
                before = {e.get('cid') for e in local_data.load().get('ignored', []) if isinstance(e, dict)}
                local_data.save({**local_data.load(), 'ignored': entries})
                after = {e.get('cid') for e in entries if isinstance(e, dict)}
                changed = sorted(c for c in before ^ after if c)
                if changed:
                    local_data.log_action(path[1:], changed)
                new_rev = current_rev(raw)
            self.send_json(200, {'ok': True, 'rev': new_rev, 'missing': missing})

    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    server.last_request = time.time()
    return server


def main(argv=None):
    ap = argparse.ArgumentParser(description='Serve the board page with one-click Ignore and Undo on 127.0.0.1.')
    ap.add_argument('--workdir', default=os.environ.get('TRIAGE_WORKDIR', 'triage_work'), help='the run folder that holds board.json')
    ap.add_argument('--port', type=int, default=0, help='0 picks a free port')
    ap.add_argument('--idle', type=int, default=1800, help='stop after this many seconds without a request')
    args = ap.parse_args(argv)
    token = secrets.token_urlsafe(16)
    server = make_server(args.workdir, token, port=args.port)
    port = server.server_address[1]
    print(json.dumps({'url': f'http://127.0.0.1:{port}/?t={token}', 'port': port, 'pid': os.getpid()}), flush=True)

    def watch():
        while True:
            time.sleep(0.5)
            if time.time() - server.last_request > args.idle:
                server.shutdown()
                return
    threading.Thread(target=watch, daemon=True).start()
    try:
        server.serve_forever()
    finally:
        server.server_close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
