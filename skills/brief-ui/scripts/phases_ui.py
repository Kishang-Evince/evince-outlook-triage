#!/usr/bin/env python3
"""The board page in the light phases design: a side panel of six KPI pills that jump to six sections, serif section headings,
compact cards with Details, an arrow button on hover, and a bottom bar with the next card.

render(data) takes the board dict (after the usual VIP, topic and ordering steps) and returns one self-contained HTML page.
Read-only: there is no Ignore, Undo or Re-write here. Every card field stays on the page (the face or Details).
"""
import html
import json


def render(d, interactive=False, token='', rev=''):
    E = lambda s: html.escape(str(s if s is not None else ''), quote=True)
    ok = lambda v: v not in (None, '', [], {})

    cards = []
    n = 0
    for key in ('must', 'waitingYou', 'waiting', 'review'):
        for v in d.get(key, []):
            n += 1
            cards.append({'n': n, 'key': key, 'v': v})

    KIND = {'must': 'Must do today', 'waitingYou': 'Awaiting you', 'waiting': 'Waiting on others', 'review': 'Review quickly'}
    c_ = d.get('commitments', {})
    meet = [str(e) for e in d.get('meetings', {}).get('entries', []) if str(e).strip()]


    def who(c):
        return c['v'].get('recipients') if c['key'] == 'waiting' else c['v'].get('person')


    def ask(c):
        return c['v'].get('asked') if c['key'] == 'waiting' else c['v'].get('ask')


    def due_text(c):
        if c['key'] == 'waiting':
            return f"{c['v'].get('daysWaiting')} days waiting" if ok(c['v'].get('daysWaiting')) else ''
        return c['v'].get('due') or ''


    def phase_of(c):
        if c['key'] == 'waiting':
            return 'later'
        due = str(c['v'].get('due', ''))
        if 'passed' in due.lower():
            return 'past'
        if (d.get('asOf') or '\x00') in due:
            return 'today'
        if not due or 'no due' in due.lower():
            return 'none'
        return 'later'


    PHASES = [('past', 'Past due', 'The date has gone. Clear these first.'),
              ('today', 'Due today', 'Fixed for today.'),
              ('later', 'Later', 'Waiting on someone else, or a date still ahead.'),
              ('none', 'No due date', 'Open items without a deadline.')]


    def fields(c):
        v = c['v']
        if c['key'] == 'waiting':
            pairs = [('Recipients', v.get('recipients')), ('Subject', v.get('subject')),
                     ('Days waiting', f"{v.get('daysWaiting')} days" if ok(v.get('daysWaiting')) else ''),
                     ('You asked', v.get('asked')), ('Sent', v.get('sent')), ('Staleness', v.get('staleness')),
                     ('Follow-up', v.get('followUp')), ('Responses', v.get('responses')), ('Link', v.get('link'))]
        else:
            pairs = [('Person', v.get('person')), ('Subject', v.get('subject')), ('Topic', v.get('topic')),
                     ('What you need to do', v.get('ask')), ("Why it's here", v.get('why')), ('Due', v.get('due')),
                     ('How sure we are', v.get('confidence')), ('Action', v.get('action')), ('Ownership', v.get('ownership')),
                     ('Messages', v.get('messages')), ('Original', v.get('original')), ('Latest', v.get('latest')),
                     ('More', v.get('more')), ('Link', v.get('link'))]
        return ''.join(f'<div class="f"><span class="k">{E(k)}</span><span class="v">{E(val)}</span></div>'
                       for k, val in pairs if ok(val))


    drafts_by = {str(r.get('messageId') or ''): r for r in (d.get('drafts') or []) if isinstance(r, dict)}

    def select_box(c):
        if not interactive:
            return ''
        return (f'<label class="sel"><input type="checkbox" class="pick" data-n="{c["n"]}" '
                f'aria-label="Select card {c["n"]}"></label>')

    def story(c):
        """One compact card. The face carries what V1 showed: who, subject, the ask, why, due, how sure. Details hold only what the
        face does not: action, ownership, thread size and the three updates (or sent and staleness for a request you made)."""
        v = c['v']
        link = (f'<a class="go" href="{E(v.get("link"))}" target="_blank" rel="noopener noreferrer" aria-label="Open in Outlook" title="Open in Outlook">'
                '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
                'stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M7 17 17 7M8 7h9v9"/></svg></a>'
                if ok(v.get('link')) else '')
        vip = ' <span class="tag vip">VIP</span>' if v.get('vip') else ''
        topic = f' <span class="tag">Topic: {E(v.get("topic"))}</span>' if ok(v.get('topic')) else ''
        dr = drafts_by.get(str(v.get('cid') or ''))
        if dr:
            label, cls = ('Rewritten', 'rewritten') if dr.get('state') == 'rewritten' else ('Draft ready', 'ready')
            topic += f' <span class="tag draft {cls}">{label}</span>'
        topic = vip + topic
        if c['key'] == 'waiting':
            line = [('Follow-up', v.get('followUp')), ('Responses', v.get('responses'))]
            grid = [('Sent', v.get('sent')), ('Staleness', v.get('staleness'))]
            upd = []
        else:
            line = [("Why it's here", v.get('why')), ('Due', v.get('due')), ('How sure we are', v.get('confidence'))]
            grid = [('What to do', v.get('action')), ('Ownership', v.get('ownership')), ('Emails in thread', v.get('messages'))]
            upd = [('Original ask', v.get('original')), ('Latest update', v.get('latest')), ('Other asks', v.get('more'))]
        line_html = ' &middot; '.join(f'<b>{E(k)}:</b> {E(val)}' for k, val in line if ok(val))
        grid_html = ''.join(f'<div class="f"><span class="k">{E(k)}</span><span class="v">{E(val)}</span></div>' for k, val in grid if ok(val))
        upd_html = ''.join(f'<div class="u"><b>{E(k)}</b><span>{E(val)}</span></div>' for k, val in upd if ok(val))
        detail = (f'<details><summary>Details <span aria-hidden="true">+</span></summary><div class="dgrid">{grid_html}</div>'
                  + (f'<div class="dupd"><span class="k">Updates</span>{upd_html}</div>' if upd_html else '') + '</details>')
        draft = ''
        if dr:
            btn = (f'<button type="button" class="draft-copy" data-id="{E(v.get("cid"))}">Copy to Copilot</button>' if interactive else '')
            seen = ' &middot; '.join(E(x) for x in (who(c), v.get('original')) if ok(x))
            orig = (f'<pre class="dtext">{E(v.get("preview"))}</pre>' if ok(v.get('preview'))
                    else '<p class="dnote">Original mail not saved on this card.</p>')
            to = f'<p class="dmeta">To {E(v.get("replyTo"))}</p>' if ok(v.get('replyTo')) else ''
            draft = ('<details class="dcard"><summary>Review draft <span aria-hidden="true">+</span></summary><div class="dcols">'
                     f'<div class="dcol orig"><p class="dlabel">Original mail</p><p class="dmeta">{seen}</p>{orig}</div>'
                     f'<div class="dcol mine"><p class="dlabel">Your draft</p>{to}'
                     f'<pre class="dtext">{E(dr.get("bodyHtml") or dr.get("body") or "")}</pre></div></div>{btn}</details>')
        return (f'<article class="item reveal" id="c{c["n"]}" data-n="{c["n"]}" data-sec="{c["key"]}">'
                f'<p class="kind">{select_box(c)}<span class="cn">{c["n"]:02d}</span>{E(KIND[c["key"]])} &middot; <span class="when">{E(due_text(c) or "No due date")}</span></p>'
                f'<h3>{E(ask(c))}</h3><p class="by">{E(who(c))} &middot; {E(v.get("subject"))}{topic}</p>'
                f'<p class="why">{line_html}</p>{detail}{draft}{link}</article>')


    def has_tag(c):
        return (ok(c['v'].get('vip')) and c['v'].get('vip') is not False) or ok(c['v'].get('topic'))


    def vip_html():
        parsed = {'VIP': [], 'TOPIC': []}
        for part in str(d.get('vipLine') or '').split('|'):
            k, _, rest = part.partition(':')
            if k.strip().upper() in parsed:
                parsed[k.strip().upper()] = [x.strip() for x in rest.split(',') if x.strip() and x.strip().lower() != 'none']
        lists = (('VIP contacts', d.get('vipContacts') or parsed['VIP']), ('VIP topics', d.get('vipTopics') or parsed['TOPIC']))
        rows = ''.join(
            f'<div class="vrow"><span class="k">{name}</span>'
            + (''.join(f'<span class="tag vip">{E(x)}</span>' for x in items) or '<span class="none">None set</span>') + '</div>'
            for name, items in lists)
        return f'<section class="vipbar" aria-label="VIP contacts and topics">{rows}</section>'

    def kpi_pills():
        """The board's six KPIs as pills. Each pill jumps to its section below, and the page highlights that section's cards."""
        c_ = d.get('commitments', {})
        names_tagged = {str(c['v'].get('person') or c['v'].get('recipients') or '') for c in cards if has_tag(c)}
        tagged = lambda key: sum(1 for c in cards if c['key'] == key and has_tag(c))
        rows = [('must', 'Must do today', len(d.get('must', [])), tagged('must')),
                ('waitingYou', 'Awaiting you', len(d.get('waitingYou', [])), tagged('waitingYou')),
                ('waiting', 'Waiting on others', len(d.get('waiting', [])), tagged('waiting')),
                ('review', 'Review quickly', len(d.get('review', [])), tagged('review')),
                ('commit', 'Commitments', len(c_.get('mine', [])) + len(c_.get('others', [])),
                 sum(1 for r in c_.get('mine', []) + c_.get('others', []) if str(r.get('who')) in names_tagged)),
                ('meet', 'Meeting prep', len(meet), 0)]
        out = ''
        for idx, (key, label, value, vt) in enumerate(rows, start=1):
            out += (f'<a class="kp" href="#sec-{key}" data-sec="{key}">'
                    f'<span class="kn">{idx:02d}</span><span class="kl">{E(label)}<small>VIP or topic: {vt}</small></span>'
                    f'<span class="kc">{value}</span></a>')
        return out


    SECTIONS = [('must', 'Must do today'), ('waitingYou', 'Awaiting you'),
                ('waiting', 'Waiting on others'), ('review', 'Review quickly')]
    sec_items = {k: sorted([c for c in cards if c['key'] == k], key=lambda c: ['past', 'today', 'later', 'none'].index(phase_of(c)) if k != 'waiting' else 0)
                 for k, _ in SECTIONS}


    def section(idx, sid, title, count, body):
        return (f'<section class="phase reveal" id="sec-{sid}" aria-labelledby="h-{sid}">'
                f'<header><span class="pn" aria-hidden="true">{idx:02d}</span>'
                f'<div><p class="eyebrow">{idx:02d} &middot; {count} item{"s" if count != 1 else ""}</p>'
                f'<h2 id="h-{sid}">{E(title)}</h2></div></header>{body}</section>')


    phase_html = ''
    for idx, (key, title) in enumerate(SECTIONS, start=1):
        items = sec_items[key]
        body = '<div class="items">' + (''.join(story(c) for c in items) or '<p class="empty">Nothing here.</p>') + '</div>'
        phase_html += section(idx, key, title, len(items), body)


    def commit_card_html(n, kind, r):
        status = E(r.get('status'))
        link = (f'<a class="go" href="{E(r.get("link"))}" target="_blank" rel="noopener noreferrer" aria-label="Open in Outlook" title="Open in Outlook">'
                '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
                'stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M7 17 17 7M8 7h9v9"/></svg></a>'
                if ok(r.get('link')) else '')
        due = E(r.get('due')) if ok(r.get('due')) else 'No due date'
        over = ' <span class="tag vip">Overdue</span>' if r.get('overdue') else ''
        label = 'Mine' if kind == 'mine' else 'Others owe me'
        return (f'<article class="item reveal" id="c{n}" data-n="{n}" data-sec="commit">'
                f'<p class="kind">{select_box({"n": n})}<span class="cn">{n:02d}</span>Commitment &middot; <span class="when">{due}</span></p>'
                f'<h3>{E(r.get("what"))}</h3><p class="by">{E(r.get("who"))} &middot; {label}{over}</p>'
                f'<p class="why"><b>Status:</b> {status}</p>{link}</article>')

    commit_html = ''
    next_n = len(cards) + 1
    for kind in ('mine', 'others'):
        for r in c_.get(kind, []):
            if isinstance(r, dict):
                commit_html += commit_card_html(next_n, kind, r)
                next_n += 1
    commit_body = (f'<div class="cards">{commit_html}</div>' if commit_html else '')


    def meet_block(e):
        lines = [x for x in e.split('\n') if x.strip()]
        return (f'<div class="event"><p class="t">{E(lines[0])}</p>'
                + ''.join(f'<p>{E(x)}</p>' for x in lines[1:]) + '</div>')


    meet_html = ''.join(meet_block(e) for e in meet)
    counts_commit = len(c_.get('mine', [])) + len(c_.get('others', []))

    # next action: first card in phase order that has a link, else the first card
    ordered = [c for code, _, _ in PHASES for c in cards if phase_of(c) == code]
    nxt = next((c for c in ordered if ok(c['v'].get('link'))), ordered[0] if ordered else None)
    bar_action = (f'<a class="next" href="#c{nxt["n"]}">Next: {E(ask(nxt))}</a>' if nxt else '<span class="next">Nothing to do</span>')
    counts = {code: sum(1 for c in cards if phase_of(c) == code) for code, _, _ in PHASES}
    bar_counts = f'{counts["past"]} past &middot; {counts["today"]} today &middot; {len(cards)} open'

    CSS = """
    :root{--ground:#F4F7EC;--panel:#FFFFFF;--ink:#14231C;--mute:#5B6B62;--lime:#D5F25B;--lime-ink:#0D1A15;--line:#DCE3D2;--ghost:rgba(20,35,28,.055);--accent:#4F6B00;color-scheme:light}
    *{box-sizing:border-box}
    html{scroll-behavior:smooth}
    body{margin:0;background:var(--ground);color:var(--ink);font:16px/1.55 "Inter","Helvetica Neue",Arial,sans-serif;-webkit-font-smoothing:antialiased}
    .shell{display:grid;grid-template-columns:230px minmax(0,1fr);min-height:100vh}
    .rail{position:sticky;top:0;height:100vh;overflow:auto;background:var(--lime);color:var(--lime-ink);padding:26px 22px;display:flex;flex-direction:column;gap:22px}
    .rail .brand{font:700 15px/1.2 "Inter",sans-serif;letter-spacing:-.01em}
    .rail .date{font:600 12px/1.4 "Inter",sans-serif;text-transform:uppercase;letter-spacing:.12em}
    .rail nav{display:flex;flex-direction:column;gap:8px;margin-top:6px}
    .kp{display:grid;grid-template-columns:26px 1fr auto;align-items:center;gap:8px;padding:9px 14px 9px 12px;border-radius:999px;background:rgba(13,26,21,.09);color:var(--lime-ink);text-decoration:none;font-weight:600}
    .kp{position:relative;transition:background .6s cubic-bezier(.23,1,.32,1),color .6s cubic-bezier(.23,1,.32,1)}
    .kp::after{content:"";position:absolute;left:44px;bottom:6px;width:0;height:3px;border-radius:999px;background:var(--lime);transition:width .6s cubic-bezier(.23,1,.32,1)}
    /* selected KPI: lime on the dark ground with a 36px lime bar, the filter-tab look of the Realiz works page */
    .kp[aria-current="true"]{background:var(--lime-ink);color:var(--lime);box-shadow:none}
    .kp[aria-current="true"] .kn{color:var(--lime);opacity:1}
    .kp[aria-current="true"] .kl small{color:var(--lime);opacity:.8}
    .kp[aria-current="true"] .kc{background:var(--lime);color:var(--lime-ink)}
    .kp[aria-current="true"]::after{width:36px}
    .kp:hover{background:rgba(13,26,21,.16)}
    .kp .kn{font:600 11px "Inter",sans-serif;opacity:.65}
    .kp .kl{display:flex;flex-direction:column;font:600 13px/1.2 "Inter",sans-serif}
    .kp .kl small{font:600 10.5px/1.3 "Inter",sans-serif;opacity:.7;margin-top:2px}
    .kp .kc{font:700 15px "Inter",sans-serif;background:var(--lime-ink);color:var(--lime);border-radius:999px;padding:2px 10px}
    .vert{writing-mode:vertical-rl;transform:rotate(180deg);font:600 11px "Inter",sans-serif;letter-spacing:.2em;text-transform:uppercase;opacity:.7;margin-top:auto}
    main{padding:0 0 120px;min-width:0}
    .hero{padding:64px 56px 40px;position:relative;overflow:hidden}
    .hero .ghostword{position:absolute;left:-20px;bottom:-40px;font:800 220px/0.8 "Inter",sans-serif;letter-spacing:-.06em;color:var(--ghost);user-select:none;pointer-events:none;white-space:nowrap}
    .hero h1{font:600 clamp(44px,7vw,84px)/1 "Inter",sans-serif;letter-spacing:-.04em;margin:0 0 14px;position:relative}
    .hero h1 em{font-style:normal;color:var(--lime)}
    .hero p{position:relative;color:var(--mute);max-width:52ch;margin:0 0 6px;font-size:17px}
    .vo{position:relative;color:var(--mute);font-size:13px;margin-top:14px}
    .phase{padding:56px 56px 24px;border-top:1px solid var(--line);position:relative;overflow:hidden;min-width:0}
    .phase>header{display:grid;grid-template-columns:auto 1fr;gap:18px;align-items:end;margin-bottom:22px}
    .pn{font:800 140px/0.8 "Inter",sans-serif;letter-spacing:-.06em;color:var(--ghost)}
    .eyebrow{font:700 12px "Inter",sans-serif;letter-spacing:.14em;text-transform:uppercase;color:var(--lime);margin:0 0 6px}
    .phase h2{font:600 44px/1.05 "Inter",sans-serif;letter-spacing:-.03em;margin:0}
    .pnote{color:var(--mute);margin:6px 0 0}
    .items{display:grid;gap:10px}
    .rail{gap:16px;scrollbar-width:thin}
    @media (max-height:760px){.vert{display:none}}
    .cn{display:inline-block;min-width:26px;margin-right:8px;font:700 12px "Inter",sans-serif;color:var(--lime)}

    .item{position:relative;background:var(--panel);border:1px solid var(--line);border-radius:16px;padding:16px 20px 14px;overflow:hidden}
    .kind{margin:0 0 8px;font:600 12px/1.3 "Inter",sans-serif;letter-spacing:.1em;text-transform:uppercase;color:var(--mute)}
    .kind .when{color:var(--lime)}
    .item h3{font:600 21px/1.25 "Inter",sans-serif;letter-spacing:-.02em;margin:0 0 4px;position:relative}
    .by{margin:0 0 10px;color:var(--mute);font-weight:600}
    .why{margin:0 0 12px;font-size:16px;position:relative}
    details summary{cursor:pointer;list-style:none;font:700 13px "Inter",sans-serif;color:var(--lime);display:inline-flex;gap:8px;align-items:center;padding:4px 0}
    details summary::-webkit-details-marker{display:none}
    details[open] summary span{transform:rotate(45deg)}
    details summary span{display:inline-block;transition:transform .25s ease}
    .fields{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px 22px;padding:14px 0 6px;border-top:1px dashed var(--line);margin-top:8px}
    .f{display:flex;flex-direction:column}
    .k{font:700 11px/1.3 "Inter",sans-serif;text-transform:uppercase;letter-spacing:.08em;color:var(--mute)}
    .f .v{font-size:15px}
    .tag{display:inline-block;margin-left:6px;padding:1px 8px;border-radius:999px;background:rgba(213,242,91,.12);color:var(--lime);font-size:12px}
    .why{font-size:14.5px;line-height:1.5;margin:4px 0 6px}
    .why b{color:var(--mute);font-weight:600}
    .by{margin:2px 0 4px;font-size:14px}
    .dgrid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px 18px;padding:12px 14px;margin-top:6px;background:rgba(255,255,255,.04);border-radius:12px}
    .dupd{padding:10px 14px 4px}
    .dupd .k{display:block;margin-bottom:4px}
    .u{display:grid;grid-template-columns:120px 1fr;gap:10px;padding:2px 0;font-size:14px}
    .u b{color:var(--mute);font-weight:600}
    .out{margin-top:8px}
    .out{display:inline-block;margin-top:8px;color:var(--lime);font-weight:700;text-decoration:none}
    .empty{color:var(--mute);margin:0}
    details.ignored,details.left{margin:0;padding:18px 56px;border-top:1px solid var(--line)}
    details.ignored summary,details.left summary{cursor:pointer;font:600 22px/1.2 "Inter",sans-serif;letter-spacing:-.02em;color:var(--ink);padding:6px 0;list-style:none}
    details.ignored summary::-webkit-details-marker,details.left summary::-webkit-details-marker{display:none}
    details.ignored summary::after,details.left summary::after{content:"+";margin-left:10px;color:var(--accent)}
    details.ignored[open] summary::after,details.left[open] summary::after{content:"\\2212"}
    details.ignored li,details.left li{display:flex;justify-content:space-between;gap:12px;align-items:center}
    .lo{flex:none;color:var(--accent);font-weight:600;text-decoration:underline;text-underline-offset:3px}
    @media (max-width:860px){details.ignored,details.left{padding-left:22px;padding-right:22px}}
    .ledger{list-style:none;padding:0;margin:0}
    .ledger li{padding:12px 0;border-bottom:1px solid var(--line)}
    .ledger li .k{display:block;margin-top:2px;text-transform:none;letter-spacing:0;font-weight:500}
    .phase>.ledger,.phase>.event{margin-left:0}
    .tail{padding:56px;border-top:1px solid var(--line)}
    .tail h2{font:600 34px/1.1 "Inter",sans-serif;letter-spacing:-.03em;margin:0 0 14px}
    .tail ul{list-style:none;padding:0;margin:0 0 26px}
    .tail li{padding:12px 0;border-bottom:1px solid var(--line)}
    .tail li .k{display:block;margin-top:2px;text-transform:none;letter-spacing:0;font-weight:500}
    .event{background:var(--panel);border:1px solid var(--line);border-radius:16px;padding:16px 20px;margin-bottom:10px}
    .event .t{font-weight:700;margin:0 0 4px}
    .event p{margin:2px 0;color:var(--mute)}
    .foot{padding:0 56px 30px;color:var(--mute);font-size:13px}
    .bar{position:fixed;left:50%;bottom:18px;transform:translateX(-50%);display:flex;align-items:center;gap:16px;background:var(--lime);color:var(--lime-ink);border-radius:999px;padding:10px 12px 10px 20px;box-shadow:0 18px 40px -12px rgba(0,0,0,.6);max-width:calc(100vw - 32px);z-index:5}
    .bar .c{font:600 13px "Inter",sans-serif;white-space:nowrap}
    .bar .next{font:700 14px "Inter",sans-serif;text-decoration:none;background:var(--lime-ink);color:var(--lime);border-radius:999px;padding:9px 16px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:46vw}
    a:focus-visible,summary:focus-visible{outline:2px solid var(--lime);outline-offset:3px}
    /* card hover, from the Realiz contact page social cards: an even zoom on all four sides (scale 1.012, no lift), lime-tinted border, deep shadow, corner glow, brighter copy */
    .item{transition:transform .6s cubic-bezier(.23,1,.32,1),background .6s cubic-bezier(.23,1,.32,1),border-color .6s cubic-bezier(.23,1,.32,1),box-shadow .6s cubic-bezier(.23,1,.32,1)}
    .item::before{content:"";position:absolute;inset:0;background:radial-gradient(circle at right top,rgba(213,242,91,.09) 0%,transparent 60%);opacity:0;transition:opacity .6s;pointer-events:none}
    .item>*{position:relative}
    .item .by,.item .why{transition:color .4s}
    .item:hover,.item:focus-within{transform:scale(1.012);background:rgba(255,255,255,.03);border-color:rgba(213,242,91,.25);box-shadow:0 40px 80px -20px rgba(0,0,0,.5)}
    .item:hover::before,.item:focus-within::before{opacity:1}
    .item:hover .by,.item:focus-within .by{color:rgba(238,243,236,.8)}
    .item:hover .why,.item:focus-within .why{color:#fff}
    .js .item.reveal{transition:opacity .6s cubic-bezier(.2,.7,.2,1),transform .6s cubic-bezier(.23,1,.32,1),background .6s cubic-bezier(.23,1,.32,1),border-color .6s cubic-bezier(.23,1,.32,1),box-shadow .6s cubic-bezier(.23,1,.32,1)}
    .js .item.reveal.in:hover,.js .item.reveal.in:focus-within{transform:scale(1.012)}
    /* arrow button: hidden until the card is hovered or focused, slides in like the Realiz social-card arrow; on its own hover it takes the selected-KPI colours (lime fill, dark arrow) */
    .item{padding-right:72px}
    .go{position:absolute;right:18px;bottom:16px;width:40px;height:40px;display:grid;place-items:center;border-radius:50%;border:1px solid rgba(213,242,91,.35);color:var(--lime);background:rgba(213,242,91,.08);text-decoration:none;opacity:0;transform:translate(-10px,10px);pointer-events:none;transition:opacity .5s cubic-bezier(.23,1,.32,1),transform .5s cubic-bezier(.23,1,.32,1),background .6s cubic-bezier(.23,1,.32,1),color .6s cubic-bezier(.23,1,.32,1),border-color .6s cubic-bezier(.23,1,.32,1)}
    .item:hover .go,.item:focus-within .go,.go:focus-visible{opacity:1;transform:none;pointer-events:auto}
    .go:hover{background:var(--lime);color:var(--lime-ink);border-color:var(--lime);transform:scale(1.08)}
    @media (hover:none){.go{opacity:1;transform:none;pointer-events:auto}}
    /* light version: same layout, light ground. Lime stays a fill colour (rail, bar, badges); text that was lime on dark uses a deep olive for contrast. */
    .hero h1{color:var(--ink)}
    .hero h1 em{color:var(--accent)}
    .eyebrow,.kind .when,.cn,details summary{color:var(--accent)}
    .tag{background:rgba(79,107,0,.12);color:var(--accent)}
    .item{box-shadow:0 1px 2px rgba(20,35,28,.05)}
    .item:hover,.item:focus-within{background:#FBFDF4;border-color:rgba(79,107,0,.35);box-shadow:0 30px 60px -24px rgba(20,35,28,.28)}
    .item:hover .by,.item:focus-within .by{color:var(--ink)}
    .item:hover .why,.item:focus-within .why{color:var(--ink)}
    .item::before{background:radial-gradient(circle at right top,rgba(213,242,91,.35) 0%,transparent 60%)}
    .dgrid{background:rgba(20,35,28,.05)}
    .go{color:var(--accent);border-color:rgba(79,107,0,.4);background:rgba(213,242,91,.35)}
    .go:hover{background:var(--lime);color:var(--lime-ink);border-color:var(--lime)}
    .hero .ghostword{color:var(--ghost)}
    .vo{color:var(--mute)}
    .foot,.pnote{color:var(--mute)}
    .bar{box-shadow:0 18px 40px -12px rgba(20,35,28,.35)}
    /* motion: content is visible by default; JS adds the reveal only where it runs */
    .js .reveal{opacity:0;transform:translateY(18px);transition:opacity .6s cubic-bezier(.2,.7,.2,1),transform .6s cubic-bezier(.2,.7,.2,1)}
    .js .reveal.in{opacity:1;transform:none}
    @media (max-width:860px){.shell{grid-template-columns:minmax(0,1fr)}.rail{position:relative;height:auto;overflow:visible;flex-direction:column;align-items:stretch;gap:12px;padding:16px}.rail nav{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:0}.kp{min-width:0;grid-template-columns:22px 1fr auto;padding:8px 10px}.kp .kl{min-width:0;font-size:12px}.vert{display:none}.hero,.phase,.tail{padding-left:22px;padding-right:22px}.phase h2{font-size:34px}.phase>header{grid-template-columns:minmax(0,1fr)}.pn{display:none}.dgrid{grid-template-columns:1fr 1fr}.u{grid-template-columns:100px 1fr}.bar{bottom:10px}.bar .c{display:none}.hero h1{font-size:40px}.item{padding-right:64px}}
    @media (prefers-reduced-motion:reduce){.go{transition:none}.kp,.kp::after{transition:none}.item,.js .item.reveal{transition:none}.item:hover,.item:focus-within,.js .item.reveal.in:hover,.js .item.reveal.in:focus-within{transform:none}html{scroll-behavior:auto}.js .reveal{opacity:1;transform:none;transition:none}details summary span{transition:none}}
.tag.vip{background:var(--lime);color:var(--lime-ink)}
.dcols{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:8px 0}
.dcol{border:1px solid var(--line);border-radius:12px;padding:12px 14px;min-width:0}
.dcol.orig{background:#EEF1EA}
.dcol.mine{background:var(--panel);border-left:3px solid var(--accent)}
.dlabel{margin:0 0 4px;font:700 11px "Inter",sans-serif;letter-spacing:.12em;text-transform:uppercase;color:var(--mute)}
.dmeta,.dnote{margin:0 0 8px;font:12px/1.4 "Inter",sans-serif;color:var(--mute)}
.dtext{white-space:pre-wrap;word-break:break-word;font:14px/1.5 "Inter",sans-serif;margin:0;color:var(--ink)}
@media (max-width:760px){.dcols{grid-template-columns:1fr}}
.vipbar{display:flex;flex-wrap:wrap;gap:12px 32px;padding:4px 56px 20px}
.vrow{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.vrow .k{font:700 12px "Inter",sans-serif;letter-spacing:.1em;text-transform:uppercase;color:var(--mute)}
.vrow .none{font:13px "Inter",sans-serif;color:var(--mute)}
@media (max-width:860px){.vipbar{padding-left:22px;padding-right:22px}}
.tag.draft.ready{background:rgba(213,242,91,.55);color:var(--lime-ink)}
.tag.draft.rewritten{background:rgba(79,107,0,.2);color:var(--accent)}
    """

    JS = """
    (function(){
      document.documentElement.classList.add('js');
      var els=[].slice.call(document.querySelectorAll('.reveal'));
      if(!('IntersectionObserver' in window)){els.forEach(function(e){e.classList.add('in');});return;}
      var io=new IntersectionObserver(function(entries){
        entries.forEach(function(en){ if(en.isIntersecting){ en.target.classList.add('in'); io.unobserve(en.target); } });
      },{threshold:.12});
      els.forEach(function(e){io.observe(e);});
      var pills=[].slice.call(document.querySelectorAll('.kp[data-sec]'));
      pills.forEach(function(p){
        p.addEventListener('click',function(){
          pills.forEach(function(q){q.setAttribute('aria-current', q===p?'true':'false');});
          var t=document.getElementById('sec-'+p.dataset.sec);
          if(t) t.classList.add('in');
        });
      });
    })();
    """


    ICSS = """
.sel{display:inline-flex;align-items:center;margin-right:12px;vertical-align:-4px}
.pick{appearance:none;-webkit-appearance:none;display:inline-grid;place-content:center;width:18px;height:18px;margin:0;border:1.5px solid #9AA891;border-radius:6px;background:var(--panel,#fff);cursor:pointer;transition:background .2s,border-color .2s}
.pick::after{content:"";width:9px;height:5px;border-left:2px solid #fff;border-bottom:2px solid #fff;transform:rotate(-45deg) translate(1px,-1px) scale(0);transition:transform .15s}
.pick:checked{background:var(--accent,#4F6B00);border-color:var(--accent,#4F6B00)}
.pick:checked::after{transform:rotate(-45deg) translate(1px,-1px) scale(1)}
.pick:focus-visible{outline:2px solid var(--accent,#4F6B00);outline-offset:2px}
.dcard .draft-copy{font:600 13px "Inter",sans-serif;border:1px solid var(--line);border-radius:999px;padding:7px 14px;cursor:pointer;background:var(--lime);color:var(--lime-ink)}
.item[aria-selected="true"]{border-color:var(--accent,#4F6B00);box-shadow:0 0 0 2px rgba(79,107,0,.25)}
.igbar{position:fixed;right:24px;bottom:84px;z-index:6;display:flex;align-items:center;gap:12px;background:var(--lime-ink);color:var(--lime);border-radius:999px;padding:8px 8px 8px 18px;font:600 14px "Inter",sans-serif;box-shadow:0 18px 40px -12px rgba(20,35,28,.35)}
.igbar[hidden]{display:none}
.igbar button,.undo{font:600 13px "Inter",sans-serif;border:0;border-radius:999px;padding:8px 16px;cursor:pointer;background:var(--lime);color:var(--lime-ink)}
.undo{background:transparent;border:1px solid var(--line);color:var(--ink)}
.undo:hover{border-color:var(--ink)}
@media (max-width:860px){.igbar{right:12px;bottom:70px}}
.ddlg{border:0;border-radius:18px;padding:24px;width:min(560px,92vw);background:var(--panel);color:var(--ink);box-shadow:0 30px 60px -20px rgba(20,35,28,.4)}
.ddlg::backdrop{background:rgba(20,35,28,.35)}
.ddlg h3{font:600 20px "Inter",sans-serif;margin:0 0 6px}
.ddlg label{display:grid;gap:6px;margin:10px 0;font:600 13px "Inter",sans-serif}
.ddlg input,.ddlg textarea,.ddlg select{font:400 14px/1.45 "Inter",sans-serif;padding:8px 10px;border:1px solid var(--line);border-radius:10px;background:#fff;color:var(--ink)}
.ddlg .dbtns{display:flex;gap:8px;flex-wrap:wrap;margin-top:14px}
.ddlg button,.drafts button{font:600 13px "Inter",sans-serif;border:1px solid var(--line);border-radius:999px;padding:7px 14px;cursor:pointer;background:var(--panel);color:var(--ink)}
.ddlg #draft-save{background:var(--lime);color:var(--lime-ink);border-color:var(--lime)}
.ddlg button:disabled{opacity:.45;cursor:default}
.drafts{padding:8px 56px 24px}
.draft-item{display:flex;gap:8px;align-items:center;flex-wrap:wrap;padding:8px 0;border-bottom:1px solid var(--line)}
#draft-create{margin-top:12px}
"""
    IJS = """
(function(){
  var TOKEN=__TOKEN__, REV=__REV__;
  var picks=[].slice.call(document.querySelectorAll('.pick'));
  var bar=document.getElementById('igbar'), txt=document.getElementById('igtxt'), btn=document.getElementById('igbtn');
  function chosen(){return picks.filter(function(p){return p.checked;}).map(function(p){return parseInt(p.dataset.n,10);});}
  function refresh(){var c=chosen();bar.hidden=!c.length;txt.textContent=c.length?('Ignore '+c.join(', ')):'';}
  function act(path,numbers){
    fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Board-Token':TOKEN},body:JSON.stringify({numbers:numbers,rev:REV})})
      .then(function(r){return r.json().then(function(j){return {status:r.status,body:j};},function(){return {status:r.status,body:null};});})
      .then(function(res){
        if(res.status===200){location.reload();return;}
        bar.hidden=false;
        if(res.status===409){txt.textContent='The board changed, reloading';setTimeout(function(){location.reload();},900);return;}
        txt.textContent=(res.body&&res.body.error)||('The board server sent an unexpected reply ('+res.status+')');
      })
      .catch(function(){bar.hidden=false;txt.textContent='Could not reach the board server';});
  }
  picks.forEach(function(p){p.addEventListener('change',function(){
    var item=p.closest('.item');if(item)item.setAttribute('aria-selected',p.checked?'true':'false');refresh();});});
  btn.addEventListener('click',function(){var c=chosen();if(c.length)act('/ignore',c);});
  [].slice.call(document.querySelectorAll('[data-undo]')).forEach(function(b){
    b.addEventListener('click',function(){act('/undo',[parseInt(b.dataset.undo,10)]);});});
})();
"""

    def ignored_html():
        rows = [r for r in (d.get('ignored') or []) if isinstance(r, dict)]
        if not rows:
            return ''

        def undo(r):
            if not interactive:
                return ''
            return (f'<button type="button" class="undo" data-undo="{int(r.get("n") or 0)}" '
                    f'aria-label="Undo ignoring {E(r.get("subject"))}">Undo</button>')
        items = ''.join(
            f'<li><span><b>{E(r.get("subject"))}</b> <span class="k">{len(r.get("cards") or [])} card'
            f'{"" if len(r.get("cards") or []) == 1 else "s"}</span></span>{undo(r)}</li>' for r in rows)
        return (f'<details class="ignored" open id="sec-ignored"><summary>Ignored ({len(rows)})</summary>'
                f'<ul class="ledger">{items}</ul></details>')

    def left_out_html():
        rows = [r for r in (d.get('excluded') or []) if isinstance(r, dict)]
        if not rows:
            return ''

        def open_link(r):
            url = str(r.get('link') or '')
            return (f'<a class="lo" href="{E(url)}" target="_blank" rel="noopener noreferrer">Open</a>'
                    if url.startswith('https://') else '')
        items = ''.join(
            f'<li><span><b>{E(r.get("subject"))}</b> <span class="k">{E(r.get("from"))} &middot; {E(r.get("reason"))}</span></span>'
            f'{open_link(r)}</li>' for r in rows)
        return (f'<details class="left" id="sec-left"><summary>Left out of this brief ({len(rows)})</summary>'
                f'<ul class="ledger">{items}</ul></details>')

    def drafts_html():
        if not interactive:
            return ''
        rows = [r for r in (d.get('drafts') or []) if isinstance(r, dict)]
        cards = []
        for key in ('must', 'waitingYou', 'waiting', 'review'):
            for v in d.get(key, []):
                if isinstance(v, dict) and str(v.get('cid') or '').strip():
                    cards.append({'cid': str(v['cid']), 'subject': str(v.get('subject') or ''),
                                  'link': str(v.get('link') or '') if str(v.get('link') or '').startswith('https://') else ''})
        payload = json.dumps({'cards': cards, 'drafts': [{'messageId': str(r.get('messageId') or ''), 'subject': str(r.get('subject') or ''),
                                                          'bodyHtml': str(r.get('bodyHtml') or '')} for r in rows]},
                             ensure_ascii=False).replace('<', '\\u003c')
        items = ''.join(
            f'<div class="draft-item"><b>{E(r.get("subject"))}</b> '
            f'<span class="tag draft {"rewritten" if r.get("state") == "rewritten" else "ready"}">'
            f'{"Rewritten" if r.get("state") == "rewritten" else "Draft ready"}</span> '
            f'<button type="button" class="draft-revise" data-id="{E(r.get("messageId"))}">Revise</button> '
            f'<button type="button" class="draft-copy" data-id="{E(r.get("messageId"))}">Copy to Copilot</button></div>'
            for r in rows)
        listing = (f'<details open><summary>Drafts ({len(rows)})</summary>{items}</details>' if rows else '')
        return (f'<div class="drafts">{listing}<button type="button" id="draft-create">+ New draft</button></div>'
                '<dialog id="draft-dlg" class="ddlg" aria-labelledby="draft-title"><form method="dialog" onsubmit="return false">'
                '<h3 id="draft-title">Reply draft</h3>'
                '<label>Reply to <select id="draft-card"></select></label>'
                '<label>Subject <input id="draft-subject" readonly></label>'
                '<label>Reply body <textarea id="draft-body" rows="10"></textarea></label>'
                '<p id="draft-status" role="status" aria-live="polite"></p>'
                '<div class="dbtns"><button type="button" id="draft-save">Save draft</button>'
                '<button type="button" id="draft-copy-prompt">Copy to Copilot</button>'
                '<button type="button" id="draft-delete" disabled>Delete</button>'
                '<button type="button" id="draft-cancel">Close</button></div></form></dialog>'
                f'<script type="application/json" id="drafts-data">{payload}</script>')

    def js_literal(value):
        return json.dumps(str(value)).replace('<', '\\u003c')

    VO_TEXT = ('Ignore hides cards on this board only. Nothing in Outlook changes.' if interactive else
               'View only. Ignore, Undo and draft Re-write need write access and are not available yet.')

    IBAR = '<div id="igbar" class="igbar" role="status" aria-live="polite" hidden><span id="igtxt"></span><button id="igbtn" type="button">Ignore</button></div>'
    ISCRIPT = '<script>' + IJS.replace('__TOKEN__', js_literal(token)).replace('__REV__', js_literal(rev)) + '</script>'
    DJS = r"""
(function(){
  var TOKEN=__TOKEN__;
  var node=document.getElementById('drafts-data');
  var dlg=document.getElementById('draft-dlg');
  if(!node||!dlg) return;
  var data=JSON.parse(node.textContent);
  var sel=document.getElementById('draft-card'), subj=document.getElementById('draft-subject'), body=document.getElementById('draft-body');
  var status=document.getElementById('draft-status'), saveBtn=document.getElementById('draft-save'), delBtn=document.getElementById('draft-delete');
  var existing=null;
  function say(t){status.textContent=t;}
  function findDraft(id){for(var i=0;i<data.drafts.length;i++){if(data.drafts[i].messageId===id)return data.drafts[i];}return null;}
  function optionFor(id){for(var i=0;i<sel.options.length;i++){if(sel.options[i].value===id)return sel.options[i];}return null;}
  function addOption(id,s){var o=document.createElement('option');o.value=id;o.textContent=s;o.dataset.subject=s;sel.appendChild(o);return o;}
  function loadFor(id){
    var draft=findDraft(id), o=optionFor(id);
    subj.value=draft?draft.subject:(o?o.dataset.subject:'');
    body.value=draft?draft.bodyHtml:'';
    existing=draft?id:null;
    delBtn.disabled=!draft;
  }
  function openEditor(id){
    sel.innerHTML='';
    data.cards.forEach(function(c){addOption(c.cid,c.subject);});
    var draft=id?findDraft(id):null;
    if(draft&&!optionFor(draft.messageId)) addOption(draft.messageId,draft.subject);
    say('');
    if(!sel.options.length){say('No card has an id to draft a reply to.');saveBtn.disabled=true;}
    else{saveBtn.disabled=false;sel.value=draft?draft.messageId:sel.options[0].value;loadFor(sel.value);}
    if(dlg.showModal){dlg.showModal();}else{dlg.setAttribute('open','');}
  }
  function post(path,obj,done){
    fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Board-Token':TOKEN},body:JSON.stringify(obj)})
      .then(function(r){return r.json().then(function(j){return {status:r.status,body:j};},function(){return {status:r.status,body:null};});})
      .then(function(res){
        if(res.status===200){done();return;}
        say((res.body&&res.body.error)||('The board server sent an unexpected reply ('+res.status+')'));
      })
      .catch(function(){say('Could not reach the board server');});
  }
  function linkFor(id){for(var i=0;i<data.cards.length;i++){if(data.cards[i].cid===id)return data.cards[i].link;}return '';}
  function promptFor(id,s,text){
    var l=linkFor(id);
    return 'Create an Outlook reply draft. Do not send it.\nReply to this email: '+(l||'search your mailbox for the subject below')+'\nSubject: '+s+'\nBody (plain text):\n'+text;
  }
  function copy(text){
    function fallback(){
      var t=document.createElement('textarea');t.value=text;t.setAttribute('readonly','');t.style.position='fixed';t.style.opacity='0';
      document.body.appendChild(t);t.select();var ok=false;
      try{ok=document.execCommand('copy');}catch(e){}
      document.body.removeChild(t);return ok;
    }
    function done(ok){say(ok?'Copied. Paste it into the chat.':'Could not copy. Select the text in the editor and copy it.');}
    if(navigator.clipboard&&navigator.clipboard.writeText){
      navigator.clipboard.writeText(text).then(function(){done(true);},function(){done(fallback());});
    }else{done(fallback());}
  }
  document.getElementById('draft-create').addEventListener('click',function(){openEditor(null);});
  [].slice.call(document.querySelectorAll('.draft-revise')).forEach(function(b){
    b.addEventListener('click',function(){openEditor(b.dataset.id);});});
  [].slice.call(document.querySelectorAll('.draft-copy')).forEach(function(b){
    b.addEventListener('click',function(){
      var d=findDraft(b.dataset.id);
      if(d){copy(promptFor(d.messageId,d.subject,d.bodyHtml));var t=b.textContent;b.textContent='Copied';setTimeout(function(){b.textContent=t;},1500);}
    });});
  sel.addEventListener('change',function(){loadFor(sel.value);});
  saveBtn.addEventListener('click',function(){
    var id=sel.value, text=body.value;
    if(!id){say('No card has an id to draft a reply to.');return;}
    if(!text.trim()){say('Write the reply first.');return;}
    var o=optionFor(id);
    post('/draft',{messageId:id,subject:o?o.dataset.subject:subj.value,bodyHtml:text},function(){location.reload();});
  });
  delBtn.addEventListener('click',function(){
    if(!existing) return;
    post('/draft/delete',{messageId:existing},function(){location.reload();});
  });
  document.getElementById('draft-copy-prompt').addEventListener('click',function(){
    var o=optionFor(sel.value);
    copy(promptFor(sel.value,o?o.dataset.subject:subj.value,body.value));
  });
  document.getElementById('draft-cancel').addEventListener('click',function(){
    if(dlg.close){dlg.close();}else{dlg.removeAttribute('open');}
  });
})();
"""
    DSCRIPT = '<script>' + DJS.replace('__TOKEN__', js_literal(token)) + '</script>'

    def build():
        return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                f'<title>Daily brief</title><style>{CSS}{ICSS if interactive else ""}</style></head><body><div class="shell">'
                f'<aside class="rail"><span class="brand">Daily brief</span><span class="date">{E(d.get("asOf"))}</span>'
                f'<nav aria-label="Summary">{kpi_pills()}</nav>'
                f'<span class="vert">{E(d.get("vipLine"))}</span></aside>'
                f'<main><section class="hero"><span class="ghostword" aria-hidden="true">{len(cards):02d}</span>'
                f'<h1>{counts["past"] + counts["today"]} to act on, <em>{len(cards)}</em> open.</h1>'
                f'<p>{E(d.get("summary"))}</p>'
                f'<p class="vo">{VO_TEXT}</p></section>'
                f'{vip_html()}{phase_html}'
                f'{section(5, "commit", "Commitments", counts_commit, commit_body)}'
                f'{section(6, "meet", "Meeting prep", len(meet), meet_html)}'
                f'{drafts_html()}{ignored_html()}{left_out_html()}'
                f'<p class="foot">{E(d.get("summary"))}</p></main>'
                f'<div class="bar" role="region" aria-label="Next action"><span class="c">{bar_counts}</span>{bar_action}</div>'
                f'{IBAR if interactive else ""}'
                f'<script>{JS}</script>{(ISCRIPT + DSCRIPT) if interactive else ""}</div></body></html>')

    return build()
