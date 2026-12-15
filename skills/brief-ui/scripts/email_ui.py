#!/usr/bin/env python3
"""The emailed brief: the approved design as email-safe tables.

No script, iframe, form, button or CSS variable, no flex or grid, so Outlook and Gmail draw it. The detail fields are always shown,
the KPI tiles are static, and each card with a link has an Open in Outlook button so the reader never has to go find the message.
There is no Ignore control, the chat board has it.
Every value that comes from the board is escaped here.
"""
import os

import components as co

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets')
E = co.escape
SEC_TONE = {k: tone for k, _, tone in co.SECTIONS}
INK, MUTED, LINE, SUNK, SURF = '#1B1B1B', '#727272', '#E5E5E5', '#F0F0F0', '#FFFFFF'
TONE = {'bad': ('#B3261E', '#FFE7DE'), 'warn': ('#84440B', '#FFEFB4'), 'teal': ('#0A5C8A', '#D4EFFF'), 'blue': ('#343CED', '#ECEDFE'), 'green': ('#4D6A00', '#EDF8C0'), 'plum': ('#4A3FC2', '#E4DEFF'), 'pink': ('#A3245F', '#FFE0EE'),
        'late': ('#B3261E', '#FFE7DE'), 'mid': ('#84440B', '#FFEFB4'), 'ok': (MUTED, SUNK)}
TBL = 'role="presentation" cellpadding="0" cellspacing="0"'


def css():
    with open(os.path.join(ASSETS, 'email.css'), encoding='utf-8') as f:
        return f.read()


def pill(label, tone='ok'):
    fg, bg = TONE[tone]
    return f'<span style="display:inline-block;background:{bg};color:{fg};font-size:11px;line-height:16px;font-weight:bold;padding:2px 10px;border-radius:99px;white-space:nowrap">{E(label)}</span>'


def vip(label, fg='#84440B', bg='#FFEFB4'):
    return f'<span style="display:inline-block;background:{bg};color:{fg};font-size:11px;line-height:16px;font-weight:bold;padding:2px 10px;border-radius:99px;margin:0 6px 4px 0">{E(label)}</span>'


def button(url, label, primary):
    bg, fg, bd = ('#343CED', '#FFFFFF', '#343CED') if primary else (SURF, INK, '#CCCCCC')
    pad = '10px 20px' if primary else '6px 14px'
    size = 14 if primary else 13
    return (f'<a href="{E(url)}" target="_blank" rel="noopener noreferrer" style="display:inline-block;background:{bg};color:{fg};border:1px solid {bd};'
            f'border-radius:999px;padding:{pad};font-size:{size}px;line-height:18px;font-weight:bold;text-decoration:none;white-space:nowrap">{E(label)} &#8599;</a>')


def sec_head(title, count, tone):
    fg, bg = TONE[tone]
    label = f'<span style="display:inline-block;background:{bg};color:{fg};font-size:15px;font-weight:bold;letter-spacing:.04em;' \
            f'text-transform:uppercase;padding:7px 18px;border-radius:99px;white-space:nowrap">{count} &middot; {E(title)}</span>'
    line = (f'valign="middle"><table {TBL} width="100%"><tr>'
            f'<td style="border-top:2px solid {fg};font-size:1px;line-height:1px">&nbsp;</td></tr></table></td>')
    return (f'<table {TBL} width="100%" style="margin:26px 0 12px 0"><tr><td width="20" {line}'
            f'<td width="1%" style="padding:0 10px" valign="middle">{label}</td><td {line}</tr></table>')


def card_html(n, key, v):
    fg, bg = TONE[SEC_TONE[key]]
    tags = ''.join(' ' + vip(t, fg, bg) for t in v['tags'])
    line = ' &middot; '.join(f'<b style="color:{INK}">{E(k)}:</b> {co.esc(val)}' for k, val in v['line'] if co.has(val))
    cells = ''.join(f'<td class="g4" width="25%" valign="top" style="padding:8px 10px"><span class="lab">{E(k)}</span><br>'
                     f'<span style="font-size:14px;font-weight:bold;color:{INK}">{co.esc(val)}</span></td>' for k, val in v['grid'])
    upd = (f'<tr><td colspan="4" style="padding:8px 10px;border-top:1px solid {LINE}"><span class="lab">Updates</span><br>'
           f'<table {TBL} width="100%" style="margin:4px 0 0 0">'
           + ''.join(f'<tr><td width="118" valign="top" style="padding:2px 8px 2px 0;font-size:12.5px;color:{MUTED};white-space:nowrap"><b style="color:{MUTED}">{E(k)}</b></td>'
                     f'<td valign="top" style="padding:2px 0;font-size:13.5px;line-height:19px;color:{INK}"><span style="color:{INK}">{co.esc(val)}</span></td></tr>' for k, val in v['updates'])
           + '</table></td></tr>') if v['updates'] else ''
    strip = (f'<table {TBL} width="100%" style="margin:10px 0 0 0"><tr><td align="right">{button(v["link"], "Outlook", False)}</td></tr></table>'
             if v['link'] else '')
    return (f'<table {TBL} width="100%" style="margin:0 0 12px 0;background:{SURF};border:1px solid {LINE};border-radius:16px"><tr><td style="padding:14px 18px 12px 18px">'
            f'<table {TBL} width="100%"><tr><td width="46" valign="top"><table {TBL}><tr><td align="center" valign="middle" width="30" height="30" '
            f'style="width:30px;height:30px;border:2px solid {fg};border-radius:10px;background:{bg};color:{fg};font-size:14px;font-weight:bold">{n}</td></tr></table></td>'
            f'<td valign="top"><b style="font-size:17px;line-height:22px;color:{INK}">{co.esc(v["who"])}</b>{tags}<br><span style="font-size:13.5px;color:{MUTED}">{co.esc(v["subject"])}</span></td>'
            f'<td align="right" valign="top">{pill(v["days"], v["tone"])}</td></tr></table>'
            f'<table {TBL} width="100%" style="margin:12px 0 8px 0"><tr><td style="background:{SUNK};border-left:4px solid {fg};border-radius:14px;padding:9px 14px">'
            f'<span class="lab">{E(v["ask_label"])}</span><br><b style="font-size:17px;line-height:23px;color:{INK}">{co.esc(v["ask"])}</b></td></tr></table>'
            f'<p style="margin:0 0 10px 0;font-size:13.5px;line-height:20px;color:{MUTED}">{line}</p>'
            f'<table {TBL} width="100%" style="border:1px solid {LINE};border-radius:12px"><tr>{cells}</tr>{upd}</table>'
            f'{strip}</td></tr></table>')


def kpi_html(tiles):
    per = len(tiles) if len(tiles) <= 4 else 3
    rows = []
    for i in range(0, len(tiles), per):
        cells = []
        for t in tiles[i:i + per]:
            fg = TONE[t['tone']][0]
            num = INK if t['value'] else MUTED
            note = f'<tr><td style="padding:0 12px 10px 12px;font-size:12px;color:{MUTED}">{E(t["note"])}</td></tr>' if t.get('note') else ''
            pad = '0 12px 4px 12px' if t.get('note') else '0 12px 10px 12px'
            cells.append(f'<td class="kpi-td" width="{100 // per}%" valign="top" style="padding:0 8px 8px 0"><table {TBL} width="100%" style="background:{SURF};border:1px solid {LINE};border-left:4px solid {fg};border-radius:16px">'
                         f'<tr><td style="padding:10px 12px 0 12px"><span class="lab" style="letter-spacing:.5px">{E(t["label"])}</span></td></tr>'
                         f'<tr><td style="padding:{pad};font-size:28px;line-height:34px;font-weight:bold;color:{num}">{t["value"]}</td></tr>{note}</table></td>')
        rows.append(f'<tr>{"".join(cells)}</tr>')
    return f'<table {TBL} width="100%" style="margin:0 0 6px 0">{"".join(rows)}</table>'


def commit_html(rows):
    out = []
    for kind, label in (('mine', 'Mine'), ('others', 'Others owe me')):
        group = [r for r in rows if r['kind'] == kind]
        if not group:
            continue
        fg, bg = ('#4A3FC2', '#D8D0FF') if kind == 'mine' else ('#4D6A00', '#EDF8C0')
        out.append(f'<p style="margin:14px 0 8px 0;font-size:11px;font-weight:bold;letter-spacing:1px;text-transform:uppercase;color:{MUTED}">{label}</p>')
        for r in group:
            st = (pill(r['status']) if r['status'] else '') + (' ' + pill('Overdue', 'late') if r['overdue'] else '') + ('<br>' + button(r['link'], 'Outlook', False) if r['link'] else '')
            out.append(f'<table {TBL} width="100%" style="margin:0 0 10px 0;background:{SURF};border:1px solid {LINE};border-radius:14px"><tr><td style="padding:12px 16px">'
                       f'<table {TBL} width="100%"><tr><td width="46" valign="top"><table {TBL}><tr><td align="center" valign="middle" width="30" height="30" style="width:30px;height:30px;border:2px solid {fg};border-radius:17px;background:{bg};color:{fg};font-size:12px;font-weight:bold">{E(r["badge"])}</td></tr></table></td>'
                       f'<td valign="top"><b style="font-size:15px;color:{INK}">{co.esc(r["headline"])}</b><br><span style="font-size:13px;color:{MUTED}">{co.esc(r["sentence"])} &middot; Due {co.esc(r["due"])}</span></td>'
                       f'<td align="right" valign="top">{st}</td></tr></table></td></tr></table>')
    return ''.join(out)


def meeting_html(ms):
    """The same meeting card as the chat board, in email tables: why sentence, what to do first, related emails, heads-up lines and left-over notes."""
    out = []
    src = lambda x: f' <a href="{E(x["link"])}" target="_blank" rel="noopener noreferrer" style="color:#343CED;text-decoration:none;font-size:12px;white-space:nowrap">Source &#8599;</a>' if x['link'] else ''
    lab = lambda t: f'<div style="margin:10px 0 3px 0;font-size:11px;font-weight:bold;letter-spacing:1px;text-transform:uppercase;color:{MUTED}">{t}</div>'
    for m in ms:
        tagp = ''.join(' ' + pill(x, 'mid') for x in m['tags'])
        why = f'<div style="margin:6px 0 0 0;font-size:13.5px;color:{INK}"><b style="color:{MUTED}">Why:</b> <b>{co.esc(m["why"])}</b></div>' if m['why'] else ''
        todo = (lab(f'Before the meeting ({len(m["todo"])})') + '<ul style="margin:0;padding:0 0 0 18px;font-size:13.5px;color:' + INK + '">' + ''.join(
            f'<li style="margin:0 0 3px 0">{co.esc(x["text"])} ({E(x["when"])}){src(x)}</li>' for x in m['todo']) + '</ul>') if m['todo'] else ''
        threads = ''.join(
            f'<div style="margin:0 0 6px 0;font-size:13.5px;color:{INK}"><b>{co.esc(t["subject"])}</b> <span style="font-size:12px;color:{MUTED}">{E(t["match"])}</span>'
            + (f'<br><span style="font-size:13px;color:{MUTED}">Where it stands: {co.esc(t["status"])}</span>' if t['status'] else '')
            + (f'<br><span style="font-size:13px;color:{MUTED}">Still open: {co.esc(t["open"])}</span>' if t['open'] else '') + '</div>' for t in m['threads'])
        threads = lab(f'Related emails ({len(m["threads"])})') + threads if threads else ''
        heads = ''.join(f'<div style="margin:8px 0 0 0;padding:5px 10px;border-radius:8px;background:#FFEFB4;color:#84440B;font-size:13px">Heads-up: {co.esc(x)}</div>' for x in m['alerts'])
        notes = ('<ul style="margin:6px 0 0 0;padding:0 0 0 18px;font-size:13.5px;color:' + INK + '">' + ''.join(f'<li style="margin:0 0 3px 0">{E(x)}</li>' for x in m['notes']) + '</ul>') if m['notes'] else ''
        flag = pill('Not summarized') if m['pending'] else pill(m['level_label'], m['level_tone'])
        title = (f'<a href="{E(m["link"])}" target="_blank" rel="noopener noreferrer" style="color:{INK};text-decoration:none">{co.esc(m["title"])}</a>' if m['link'] else co.esc(m['title']))
        flag += '<br>' + button(m['link'], 'Outlook', False) if m['link'] else ''
        out.append(f'<table {TBL} width="100%" style="margin:0 0 10px 0;background:{SURF};border:1px solid {LINE};border-radius:14px"><tr><td style="padding:12px 16px">'
                   f'<table {TBL} width="100%"><tr><td width="46" valign="top"><table {TBL}><tr><td align="center" valign="middle" width="30" height="30" style="width:30px;height:30px;border:2px solid #A3245F;border-radius:10px;background:#FFE0EE;color:#A3245F;font-size:13px;font-weight:bold">{m["rank"]}</td></tr></table></td>'
                   f'<td valign="top"><b style="font-size:15px;color:{INK}">{title}</b>{tagp}<br><span style="font-size:13px;color:{MUTED}">{E(m["time"])}</span>{why}{todo}{threads}{heads}{notes}</td>'
                   f'<td align="right" valign="top">{flag}</td></tr></table></td></tr></table>')
    return ''.join(out)


def left_out_html(rows):
    if not rows:
        return ''
    items = []
    for r in rows:
        subject = (f'<a href="{E(r["link"])}" target="_blank" rel="noopener noreferrer" style="color:{INK};text-decoration:underline">{co.esc(r["subject"])}</a>' if r['link'] else co.esc(r['subject']))
        items.append(f'<tr><td style="padding:8px 0;border-top:1px solid {LINE}"><b style="font-size:14px;color:{INK}">{subject}</b><br>'
                     f'<span style="font-size:12.5px;color:{MUTED}">{co.esc(r["from"])} &middot; {E(r["reason"])}</span></td>'
                     f'<td align="right" valign="top" style="padding:8px 0;border-top:1px solid {LINE}">{pill(r["label"])}</td></tr>')
    return sec_head('Left out of this brief', len(rows), 'ok') + f'<table {TBL} width="100%">{"".join(items)}</table>'


def page(c):
    """c is the context of render.build_ctx."""
    mode = co.TITLE
    body = []
    if c['empty']:
        body.append(f'<table {TBL} width="100%" style="background:{SURF};border:1px solid {LINE};border-radius:14px"><tr><td style="padding:14px 16px;font-size:15px;font-weight:bold;color:{INK}">{E(c["empty_text"])}</td></tr></table>')
    for key, title, tone, items in c['sections']:
        if items:
            body.append(sec_head(title, len(items), tone) + ''.join(card_html(n, key, v) for n, v in items))
    if c['commit']:
        body.append(sec_head('Commitments', len(c['commit']), 'plum') + commit_html(c['commit']))
    if c['meet']:
        body.append(sec_head('Meeting prep', len(c['meet']), 'pink') + meeting_html(c['meet']))
    vips = ''.join(vip(x) for x in c['vip'])
    live = '' if c['empty'] else button(c['live_link'], 'Glean Agent', True)
    sub = E(c["as_of"])
    notes = ''.join(f'<p style="margin:0 0 6px 0;font-size:13px;color:{MUTED}">{co.esc(x)}</p>' for x in c['notes'])
    foot = f'<div style="margin-top:28px;border-top:1px solid {LINE};padding-top:14px;font-size:13px;line-height:19px;color:{MUTED}">{notes}{E(c["summary"])}</div>' if (notes or co.has(c['summary'])) else ''
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<meta name="color-scheme" content="light"><meta name="x-apple-disable-message-reformatting"><title>{E(mode)} brief, {E(c["as_of"])}</title><style>{css()}</style></head>'
            f'<body style="margin:0;padding:0;background:#FAFAFA"><table {TBL} width="100%" bgcolor="#FAFAFA" style="background:#FAFAFA"><tr><td class="wrapc" align="center" style="padding:24px 10px">'
            f'<table {TBL} width="640" style="width:100%;max-width:640px"><tr><td>'
            f'<table {TBL} width="100%" style="margin:0 0 16px 0"><tr><td valign="top"><h1 style="margin:0 0 6px 0;font-size:32px;line-height:38px;font-weight:bold;color:{INK}">{E(mode)} <span style="color:#343CED">brief</span></h1>'
            f'<p style="margin:0 0 10px 0;font-size:15px;line-height:22px;color:{MUTED}">{sub}</p><div>{vips}</div></td>'
            f'<td class="stackc" align="right" valign="top" style="padding-left:12px">{live}</td></tr></table>'
            f'{"" if c["empty"] else kpi_html(c["kpis"])}{"".join(body)}{left_out_html(c["excluded"]) if c["show_left_out"] else ""}{foot}'
            '</td></tr></table></td></tr></table></body></html>')
