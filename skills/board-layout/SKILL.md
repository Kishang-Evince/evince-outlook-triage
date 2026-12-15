---
name: board-layout
description: The one fixed layout of the Outlook action board, used for the markdown board in chat when the page cannot be shown. Read it before writing the board in Step 9 of every run.
---

# Board layout

Write the board in exactly this layout whenever the chat page of the skill brief-ui cannot be used. Never use another layout, never merge cards into a list, never shorten a card. Never use an em dash or a semicolon.

Order of the output:
1. One line "**VIP and topics:** " followed by the VIP and topic entries the user named for this run (even when the board is clear). Leave out words such as none. In this version nothing is saved between runs.
2. The title line "# Daily brief, as of TODAY".
3. When there are matched items, one line "**Highlights:** " followed by them.
4. The sections, each a "## " heading with exactly this title, in this order, left out when it has no items: 1 "🔴 Must Do Today", 2 "🟡 Waiting on Your Response", 3 "🟠 Waiting on Others", 4 "🔵 Review Quickly", 5 "Commitments", 6 "Meeting prep". Keep the item order of Step 8.
5. Every note line on its own line, directly above the summary line.
6. The last line, always: "Inbound: X emails excluded (Y already replied to, Z noise). Outbound: W sent emails excluded (informational, no ask)."

Inbound card (sections 1, 2 and 4): a bold line "**Sender | Subject**", then these bullet lines in this order: "Ask: ...", "Action: ...", "Why included: ...", "Due: ...", "Confidence: ...", "Ownership: ...", "Original ask: ...", "Latest update: ...", "Messages: n", "More asks: ...", "Also waiting on: names."

Outbound card (section 3): a bold line "**To names | Subject**", then these bullet lines in this order: "What you asked: ...", "Sent: ...", "Staleness: ...", "Days waiting: n", "Follow-up: ...", "Responses: ...".

Marks go inside the bold header after the subject: " | VIP" when the item is a VIP match and " | Topic: phrase" when it is a topic match.

Print every card line in the order shown and write "not given" when its value is missing. Leave out only the lines More asks, Also waiting on and Responses when they have no value. Responses is one of: "Replied: names. Waiting: names.", "Answered by [name]", "Out of office until DATE", "Out of office (no return date)", "Auto-reply received", "Delivery failed".

Commitments: the bold labels "Mine" and "Others owe me", each a list of bullet lines "who | what | Due: date | Status: status", with " | Overdue" added when flagged.

Meeting prep: write each entry returned by Step 8F unchanged, then one bullet line per unsummarized meeting: "title, time: not summarized".

Section settings: SHOW_WAITING_ON_YOU, SHOW_WAITING_ON_OTHERS, SHOW_REVIEW_QUICKLY and SHOW_COMMITMENTS come from the run. When one is no, leave that section out completely. Section 1 and Meeting prep never depend on them. Hiding a section changes only what is written: build every section first and compute the summary line as if all sections were shown.

Numbers: number every card of Sections 1 to 4 in the order shown, one running count from 1, and write the bold header as "**N. Sender | Subject**" or "**N. To names | Subject**".

Chat page: in a chat, show the board with the skill brief-ui first. Put the "VIP and topics" line in vipLine of its JSON. Write the markdown board in this layout only when the script of brief-ui fails or the page cannot be shown.

Empty board: when sections 1 to 5 have no items, write "Inbox is clear." directly under the title line. A Meeting prep section still follows.
