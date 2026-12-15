#!/usr/bin/env python3
"""The chat board page: the approved design (Glean palette, KPI tiles, compact cards, sticky toolbar, Ignored grid).

page(ctx) returns the HTML. The buttons only send a chat message through GleanBridge.postMessage, see assets/chat.js.
Every value that comes from the board is escaped here, nothing is written raw.
"""
import os
import re

import components as co

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets')
NEW_REPLY = 'New reply since ignored.'
NO_BRIDGE = 'The buttons need the Glean chat. Type Ignore N instead.'
OUT = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M6 3h7v7M13 3 5 11"/></svg>'
DOT = {'bad': 'var(--bad)', 'warn': 'var(--warn)', 'teal': 'var(--teal)', 'blue': 'var(--accent)', 'green': 'var(--green)', 'plum': 'var(--plum)', 'pink': 'var(--pink)'}
TONE_SOFT = {'bad': 'var(--bad-soft)', 'warn': 'var(--warn-soft)', 'teal': 'var(--teal-soft)', 'blue': 'var(--accent-soft)', 'green': 'var(--green-soft)', 'plum': 'var(--plum-soft)', 'pink': 'var(--pink-soft)'}
E = co.escape
SEC_TONE = {k: tone for k, _, tone in co.SECTIONS}


def asset(name):
    with open(os.path.join(ASSETS, name), encoding='utf-8') as f:
        return f.read()


def why_html(value):
    return E(value).replace(NEW_REPLY, f'<mark>{NEW_REPLY}</mark>')


def pill(label, cls=''):
    return f'<span class="pill{" " + cls if cls else ""}">{E(label)}</span>'


def sec_head(key, title, count, tone, select=True):
    lead = f'<span class="secline lead" style="border-top:2px solid {DOT[tone]}"></span>'
    tail = f'<span class="secline" style="border-top:2px solid {DOT[tone]}"></span>'
    style = f'background:{TONE_SOFT[tone]};color:{DOT[tone]}'
    label = f'<span class="n">{count}</span> &middot; {E(title)}'
    badge = (f'<button class="secpill" type="button" data-selsec="{key}" style="{style}" title="Select every card in this section to ignore">{label}</button>'
             if select else f'<span class="secpill" style="{style}">{label}</span>')
    return f'<div class="sec" id="sec-{key}">{lead}{badge}{tail}</div>'


def review_html(n, d):
    """The review panel of a card with a draft: the original mail beside the draft, then Edit in Outlook and Re-write with a note. There is no Send, the user sends from Outlook."""
    orig = (f'<div class="pane"><span class="lab">Original mail</span><p class="meta">{co.esc(d["from"])}{" &middot; " + E(d["when"]) if d["when"] else ""}</p>'
            f'<div class="mail">{co.esc(d["original"]) or "Open it in Outlook to read it."}</div></div>')
    to = f'<p class="meta">To {co.esc(d["to"])}</p>' if d['to'] else ''
    draft = f'<div class="pane mine"><span class="lab">Your draft</span>{to}<div class="mail">{co.esc(d["body"])}</div></div>'
    edit = f'<a class="btn sm" href="{E(d["link"])}" target="_blank" rel="noopener noreferrer">Edit in Outlook {OUT}</a>' if d['link'] else ''
    return (f'<details class="more review"><summary>Review draft</summary><div class="rbox"><div class="panes">{orig}{draft}</div>'
            f'<div class="decide"><span class="meta">Send it from Outlook when it reads right.</span>{edit}</div>'
            f'<div class="fb"><label class="lab" for="fb-{n}">Not right? Tell the agent what to change</label>'
            f'<div class="fbrow"><input id="fb-{n}" class="note" type="text" maxlength="300" placeholder="For example: shorter, say Friday">'
            f'<button class="btn sm" type="button" data-act="redo" data-n="{n}">Re-write</button></div>'
            '<p class="meta">The draft is written again and stays a draft. Nothing is sent.</p></div></div></details>')


def card_html(n, key, v, drafts=False):
    d = v.get('draft') if drafts else None
    chip = f'<span class="dchip {d["state"]}">{E(co.DRAFT_STATES[d["state"]])}</span>' if d else ''
    tags = ''.join(pill(t, 'vip') for t in v['tags'])
    line = ' &middot; '.join(f'<b>{E(k)}:</b> {why_html(val) if k.startswith("Why") else co.esc(val)}' for k, val in v['line'] if co.has(val))
    grid = ''.join(f'<div><span class="lab">{E(k)}</span><b>{co.esc(val)}</b></div>' for k, val in v['grid'])
    upd = (f'<div class="full"><span class="lab">Updates</span><div class="upd">'
           + ''.join(f'<div><b>{E(k)}</b><span>{co.esc(val)}</span></div>' for k, val in v['updates']) + '</div></div>') if v['updates'] else ''
    link = (f'<a class="btn sm" href="{E(v["link"])}" target="_blank" rel="noopener noreferrer">Open in Outlook {OUT}</a>' if v['link'] else '')
    return (f'<article class="card" data-n="{n}" data-sec="{key}" data-days="{v["n"]}" data-due="{v["due_state"]}" data-vip="{1 if v["tags"] else 0}" data-tone="{SEC_TONE[key]}" data-draft="{1 if d else 0}" id="card-{n}"><div class="body"><div class="top">'
            f'<span class="rank" title="Card {n}. You can also type: Ignore {n}">{n}</span>'
            f'<div class="who"><b>{co.esc(v["who"])} {tags}</b><span>{co.esc(v["subject"])}</span></div>'
            f'{chip}<span class="days {v["tone"]}">{E(v["days"])}</span></div>'
            f'<div class="ask"><span class="lab">{E(v["ask_label"])}</span><p>{co.esc(v["ask"])}</p></div>'
            f'<p class="line">{line}</p>'
            f'<details class="more"><summary>Details</summary><div class="grid">{grid}{upd}</div></details>{review_html(n, d) if d else ""}</div>'
            f'<div class="strip"><label class="chk"><input type="checkbox" class="pick" aria-label="Select card {n}"><span>{"Select" if drafts else "Select to Ignore"}</span></label>'
            f'<span class="spacer"></span>{link}'
            '</div></article>')


def kpi_html(tiles):
    out = []
    for t in tiles:
        zero = ' zero' if not t['value'] else ''
        note = f'<small class="knote">{E(t["note"])}</small>' if t.get('note') else ''
        out.append(f'<a class="kpi {t["tone"]}{zero}" href="#sec-{t["target"]}" data-jump="sec-{t["target"]}">'
                   f'<span class="lab">{E(t["label"])}</span><b><span class="v" data-calc="{E(t["calc"])}">{t["value"]}</span></b>{note}<i class="go" aria-hidden="true">&darr;</i></a>')
    cols = len(tiles) if len(tiles) <= 4 else 3
    return f'<nav class="kpis" aria-label="Summary" style="grid-template-columns:repeat({max(cols, 1)},1fr)">' + ''.join(out) + '</nav>'


def commit_html(rows):
    out = []
    for kind, label in (('mine', 'Mine'), ('others', 'Others owe me')):
        group = [r for r in rows if r['kind'] == kind]
        if not group:
            continue
        out.append(f'<div class="group">{label}</div>')
        for r in group:
            st = (f'<span class="days ok">{E(r["status"])}</span>' if r['status'] else '') + ('<span class="days late">Overdue</span>' if r['overdue'] else '')
            link = f'<a class="btn sm" href="{E(r["link"])}" target="_blank" rel="noopener noreferrer">Open in Outlook {OUT}</a>' if r['link'] else ''
            out.append(f'<div class="crow"><span class="badge {"mine" if kind == "mine" else "owes"}">{E(r["badge"])}</span>'
                       f'<div class="main"><b>{co.esc(r["headline"])}</b><div class="meta">{co.esc(r["sentence"])} &middot; Due {co.esc(r["due"])}</div></div>'
                       f'<div class="st">{st}{link}</div></div>')
    return ''.join(out)


def meeting_html(ms):
    """One card per meeting: title and time, an importance pill, then Why with the reason. Before the meeting and Related emails fold open like Review draft, closed
    at first and with a count. The heads-up lines and any left-over notes stay in view."""
    out = []
    src = lambda x: f' <a class="src" href="{E(x["link"])}" target="_blank" rel="noopener noreferrer">Source &#8599;</a>' if x['link'] else ''
    fold = lambda label, n, inner: f'<details class="more mfold"><summary>{label} ({n})</summary>{inner}</details>'
    for m in ms:
        tagp = ''.join(f' <span class="days mid">{E(x)}</span>' for x in m['tags'])
        why = f'<p class="why"><span class="wl">Why:</span> {co.esc(m["why"])}</p>' if m['why'] else ''
        todo = fold('Before the meeting', len(m['todo']), '<ul class="prep">' + ''.join(
            f'<li>{co.esc(x["text"])} ({E(x["when"])}){src(x)}</li>' for x in m['todo']) + '</ul>') if m['todo'] else ''
        threads = fold('Related emails', len(m['threads']), ''.join(
            f'<div class="thr"><b>{co.esc(t["subject"])}</b> <span class="mt">{E(t["match"])}</span>'
            + (f'<div class="meta">Where it stands: {co.esc(t["status"])}</div>' if t['status'] else '')
            + (f'<div class="meta">Still open: {co.esc(t["open"])}</div>' if t['open'] else '') + '</div>' for t in m['threads'])) if m['threads'] else ''
        heads = ''.join(f'<div class="heads">Heads-up: {co.esc(x)}</div>' for x in m['alerts'])
        notes = ('<ul class="prep">' + ''.join(f'<li>{E(x)}</li>' for x in m['notes']) + '</ul>') if m['notes'] else ''
        flagp = '<span class="days ok">Not summarized</span>' if m['pending'] else f'<span class="days {m["level_tone"]}">{E(m["level_label"])}</span>'
        title = (f'<a class="stretch" href="{E(m["link"])}" target="_blank" rel="noopener noreferrer">{co.esc(m["title"])}</a>' if m['link'] else co.esc(m['title']))
        out.append(f'<div class="crow meetrow"><span class="badge meet">{m["rank"]}</span><div class="main"><b>{title}</b>{tagp}'
                   f'<div class="meta">{E(m["time"])}</div>{why}{todo}{threads}{heads}{notes}</div><div class="st">{flagp}</div></div>')
    return ''.join(out)


def left_out_html(rows):
    """A fold at the bottom: what the run saw and left out, one line each with the Outlook link on the subject."""
    if not rows:
        return ''
    items = []
    for r in rows:
        subject = (f'<a href="{E(r["link"])}" target="_blank" rel="noopener noreferrer">{co.esc(r["subject"])}</a>' if r['link'] else co.esc(r['subject']))
        items.append(f'<div class="crow"><div class="main"><b>{subject}</b><div class="meta">{co.esc(r["from"])} &middot; {E(r["reason"])}</div></div>'
                     f'<div class="st"><span class="days ok">{E(r["label"])}</span></div></div>')
    return (f'<details class="left"><summary><span class="dot" style="background:var(--muted)"></span>Left out of this brief {pill(len(rows))}</summary>'
            f'{"".join(items)}</details>')


def ignored_html(rows):
    """Always in the page so an Ignore can show its tile at once. Hidden when there is nothing ignored."""
    tiles = []
    for r in rows:
        first = (r.get('cards') or [{}])[0].get('card') or {}
        who = first.get('person') or first.get('recipients')
        tiles.append(f'<div class="itile"><label class="chk"><input type="checkbox" class="ipick" value="{E(r["n"])}" aria-label="Select ignored item {E(r["n"])}"></label><span class="inum">{E(r["n"])}</span><div class="itxt"><b>{co.esc(r["subject"])}</b><span>{E(who)}</span></div>'
                     f'</div>')
    return (f'<section id="ign"{"" if rows else " hidden"}><div class="sec"><span class="dot" style="background:var(--muted)"></span><h2>Ignored this session</h2><span class="pill" id="ign-n">{len(rows)}</span>'
            f'<span class="grow"></span>{pill("Tick the cards to bring back")}</div>'
            '<div class="itool"><label class="chk"><input type="checkbox" id="iall" aria-label="Select all ignored"><span>Select all</span></label>'
            '<span class="count"><b id="icnt">0</b> selected</span><span class="spacer"></span><button class="btn" type="button" id="undo-go" disabled>Undo selected</button></div>'
            f'<div class="igrid" id="igrid">{"".join(tiles)}</div></section>')


def drafts_bar(sections):
    """How many reply drafts this board shows, with a jump to the first one."""
    ns = [n for _, _, _, items in sections for n, v in items if v.get('draft')]
    if not ns:
        return ''
    word = 'reply draft is' if len(ns) == 1 else 'reply drafts are'
    return (f'<a class="dbar" href="#card-{ns[0]}" data-jump="card-{ns[0]}"><b>{len(ns)}</b> {word} ready in Outlook'
            '<span>Read them on the cards, ask for changes with Re-write, send them from Outlook.</span></a>')


def page(c):
    """c keys: mode, as_of, vip, kpis, sections [(key, title, tone, [(n, view)])], commit, meet, notes, hidden, summary,
    ignored, empty, empty_text."""
    mode = co.TITLE
    body = []
    if c['empty']:
        body.append(f'<div class="crow"><div class="main"><b>{E(c["empty_text"])}</b></div></div>')
    for key, title, tone, items in c['sections']:
        if items:
            body.append(sec_head(key, title, len(items), tone) + ''.join(card_html(n, key, v, c['drafts_on']) for n, v in items))
    if c['commit']:
        body.append(sec_head('commit', 'Commitments', len(c['commit']), 'plum', False) + commit_html(c['commit']))
    if c['meet']:
        body.append(sec_head('meet', 'Meeting prep', len(c['meet']), 'pink', False) + meeting_html(c['meet']))
    vips = ''.join(pill(x, 'vip') for x in c['vip'])
    live = ''  # the chat board is already in Glean, so there is no link to it, the cards link to Outlook instead
    toolbar = '' if c['empty'] else (
        '<div class="toolbar" id="toolbar"><label class="chk selall"><input type="checkbox" id="all" aria-label="Select all cards"><span>Select all</span></label>'
        f'<span class="count"><b id="cnt">0</b> of <span id="tot">{c["total"]}</span> selected</span><span class="spacer"></span>'
        + '<button class="btn danger" type="button" id="go" disabled>Ignore selected</button>'
        + ('<div class="fbrow bulk"><input id="fb-all" class="note" type="text" maxlength="300" placeholder="Feedback for every ticked draft, for example: more formal">'
           '<button class="btn" type="button" id="redo-go" disabled>Re-write selected</button></div>' if c['drafts_on'] else '')
        + '<span class="hint">' + ('Tick cards to ignore them, or write one note to re-write all their drafts.' if c['drafts_on'] else 'Tick the cards you do not need, then press Ignore selected.') + '</span></div>')
    notes = ''.join(f'<p class="line">{co.esc(x)}</p>' for x in c['notes']) + (f'<p class="line">Ignored items hidden: {c["hidden"]}</p>' if c['hidden'] else '')
    foot = f'<div class="foot">{notes}{E(c["summary"])}</div>' if (notes or co.has(c['summary'])) else ''
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{E(mode)} brief, {E(c["as_of"])}</title><style>{asset("chat.css")}</style></head><body><div class="wrap">'
            f'<header class="hero"><div><h1>{E(mode)} <em>brief</em></h1><p class="sub">{E(c["as_of"])}</p>'
            f'<div class="vips">{vips}</div></div>{live}</header>{"" if c["empty"] else kpi_html(c["kpis"])}{drafts_bar(c["sections"]) if c["drafts_on"] else ""}{toolbar}'
            f'{"".join(body)}{left_out_html(c["excluded"]) if c["show_left_out"] else ""}{ignored_html(c["ignored"])}{foot}'
            f'<p id="nobridge" class="line" hidden>{NO_BRIDGE}</p></div><script>{asset("chat.js")}</script></body></html>')
