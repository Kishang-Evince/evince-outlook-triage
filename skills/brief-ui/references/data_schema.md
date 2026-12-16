# JSON contract

One JSON object for both pages (chat and email). Values are plain text, the script escapes them. The script, never you, writes "not given" for a missing or empty value. Never write the literal text "not given" yourself: when you do not have a value, omit the key or leave it empty, except the optional values listed as optional, which are left out the same way.

```
asOf        optional. The date of the board, like "Nov 5, 2026". When it is missing the script writes today's date
vipLine     text, optional. The "VIP and topics" line as plain text (no markdown marks, no semicolons). Join two or more entries with " | ", for example "VIP: dana | TOPIC: pricing sheet". The script sets vip from this line alone and removes a vip mark the line does not support. A topic you set by meaning stays, and the script adds a topic whose phrase is in the subject or ask. Shown above the title in chat only
chatId      text, optional. The id of this chat, the 32 character code after /chat/ in the chat address. The Glean Agent button of the email then opens this run's chat. Leave the key out when you cannot tell the id
highlights  text, optional and not shown. Neither page draws a Highlights block. The header holds only the title, the date and the VIP and topics pills
must, waitingYou, review   lists of card
waiting                    list of waitingCard
commitments  { mine: [row], others: [row] }, optional
             Each row is a card in the Commitments section, numbered after the four card sections. Its ignore id is the promise, not the conversation, so ignoring one promise keeps the waiting card on the same thread.
meetings     { entries: [text], unsummarized: [text] }, optional. Leave the key out when INCLUDE_CALENDAR is no, so the board shows no Meeting prep tile. entries holds each meeting Step 8F actually summarized, its returned text unchanged, newlines kept.
             unsummarized holds only the meetings past Step 8F's cap of 8, as "title, time" with no summary. A summarized meeting never goes in unsummarized. When the prep note names a related email thread, keep its webLink as a last line "Link: https://..." in that entry. The script turns it into a click-through to the email and never shows the line.
notes        [text], optional. Note lines such as "Mailbox window truncated, older items may be missing.", shown above the summary
hidden       whole number, optional. How many cards the ignore filter left out. Shown as the note "Ignored items hidden: N" above the summary (chat only)
hide         [text], optional. The sections a SHOW_ setting of no hides: waitingYou, waiting, review, commitments, and leftOut for SHOW_LEFT_OUT no. The script leaves them out of both pages even if they hold rows. leftOut hides only the list "Left out of this brief" (the rows stay in board.json and the gate still counts them) and is no section, so it needs no partial. Write partial true with the others
partial      true, optional. Write it only when the board leaves sections out on purpose: a SHOW_ setting of no. The gate then accepts the reason code LATER for the rows left out
summary      text, the last line of the board. The script leaves it out of both pages when hide holds leftOut
excluded     list, optional. Written into board.json by the completeness gate (board_gate.py), never by you. One row per mail the run saw and left out: subject, from, code, reason, link. Both pages show it as "Left out of this brief" with the subject linking to Outlook, unless hide holds leftOut.
ignored      [{ n, subject, cards }], optional. The items ignored in this chat, n from 1 in the order ignored.
             The script writes it for --ignore and --undo (with the removed cards in cards). Do not write it yourself

card         person, subject, vip (true), topic, ask, action, confidence, ownership, messages,
             why, due, original, latest, more (optional), also (optional), link (optional), preview (optional, the key message text for the draft panel), replyTo (optional, the sender address),
             cid (the conversationId, always write it)
waitingCard  recipients, subject, vip (true), topic, daysWaiting, asked, sent, staleness, followUp,
             responses (optional), link (optional), cid (the conversationId, always write it)
row          who, what, due, status, overdue (true), link, cid (the conversationId of the promise, always write it)
```

ask (and asked on a sent request) is the request in your own words as one short sentence that starts with the thing to do, for example Send the security questionnaire answers by Friday. It is never a greeting, a sign-off or a line copied from the top of the email.

Accepted and not shown: draft, email, received and preview are still allowed on a card and are ignored by the script.

One design, two skins: the email and the chat board show the same title, KPI tiles, cards, Commitments and Meeting prep in the same order. Chat adds the sticky toolbar (Select all, Ignore selected), a Select box and an Ignore button on every card, tiles that jump to a section, and the Ignored grid with Undo. The email shows the detail fields always and has no controls. Links: the chat board shows Open in Outlook on a card that has a link and no link to Glean. The email shows one Glean Agent button at the top, and also an Outlook button on every card that has a link, so the reader never has to go find the message themselves.

KPI tiles: computed by the script, never written. One tile per section the board shows, in board order, each with its count and a click to that section. Must do today, Waiting on your response, Waiting on others, Review quickly, Commitments, then Meeting prep when meetings is given. A section a SHOW_ setting hides has no tile. Every tile has the same note line, VIP or topic: N, also when N is 0. The script also words the day badge (7 days overdue, Due today, Waiting 3 days) and shows a Reply action as a sentence (Reply to Carol) and leaves the other action types out because the ask already says it, so write action as the type word only. Original ask and Latest update are left out when they say the same thing (one email in the thread). The script also sets vip and topic on a card from the saved entries in vipLine, so a missed mark is filled in. In chat they recount after Ignore and Undo.

Commitments and Meeting prep: Commitments show "Mine" and "Others owe me" as rows with who, what, due, status and an Overdue mark. Write who as the person's full name and what as the action with that person's first name, for example Send the revised forecast to Dana. Put the webLink of the message the promise came from in link. The script shows the person, a line that says who promised whom, and an Outlook button. Meeting prep shows one card per meeting, rated and sorted by the script (Prepare first, Worth a look, Nothing needed). The rating comes from facts only: a VIP attendee, a related card or promise that is overdue or due today, a related email, a clash with another meeting. A VIP meeting and a meeting that mentions a saved topic also show a VIP or Topic tag on the card, and the Meeting prep tile counts them. The first line of an entry is "title, time". The lines after it are read by their label: a thread head with its match level (Revised forecast | High), then its Status and Open lines, and the gate lines Alert, On the board and Your promise. Any other line stays a plain note. The card shows a line that starts with Why, then Before the meeting (each board item or promise ends with its due state in brackets and a Source link to the email it came from) and Related emails (strong, possible or weak match) as folds that are closed at first in chat and always open in the email, and Heads-up. Never write the Alert, On the board or Your promise lines yourself. The script removes ** marks and a leading bullet from these texts.

Order: the script sorts the cards of each section by the earliest due date (no due date last), VIP or topic first on the same date, and for waiting the longest wait first. Numbering (chat): the script numbers the cards 1, 2, 3 and so on in the order must, waitingYou, waiting, review. Do not write numbers on the cards. The printed `numbers` list gives the number of every card.

Ignore and Undo (chat): the script option --ignore N[,N] takes the cards with those numbers out of board.json, adds one ignored row for each item (cards with the same subject share a row), and raises hidden by the number of cards taken out. A number with no card is skipped and reported on stderr as "note: no card N". --undo N puts ignored row N back in its place, renumbers the rows after it and lowers hidden. Both rewrite board.json after the page is made and print the same summary line. A wrong undo number prints "error: undo: no ignored item N", exits with code 2 and changes nothing.

`cid` is the conversationId of the card. In chat the script reads the saved List messages results of the run and compares the messages of that conversation. When an older message carries the category Brief: Ignored and the newest does not, it adds "New reply since ignored." to why. When the newest message carries the category it takes the card out and raises hidden by one. When cid is missing the script looks for the one conversation whose subject matches (ignoring Re: and Fwd: and case, and the sender address when the card has one). When none or several match, or the conversation is not in the saved results, the card is left as written. The summary line reports labeled and dropped.

`link` is the webLink of the key message, used for the Open in Outlook link in chat and in the email. Only an https address is used, anything else is dropped.

A due value that ends with "passed" gives the days overdue. The sections are left out when they have no cards. A board with no cards, no commitments and no meetings shows "Inbox is clear." and has no live-board link.

Summary line printed by the script in chat mode, for example:

```
{"cards":3,"sections":{"must":1,"waitingYou":1,"waiting":1,"review":0},"ignored":1,"hidden":1,"labeled":0,"dropped":0,"buttons":4,"numbers":[{"n":1,"subject":"Audit evidence","section":"must"},{"n":2,"subject":"Board deck inputs","section":"waitingYou"},{"n":3,"subject":"Re:Delivery date","section":"waiting"}],"bytes":9120}
```

In email mode the line holds cards, sections, commitment_rows, meeting_cards and bytes.

Example:

```
{"asOf":"Nov 5, 2026","must":[{"person":"Alice Morgan","subject":"Audit evidence","ask":"Send the audit evidence.","action":"Send","confidence":"High","ownership":"Owned","messages":1,"why":"Direct request with a past deadline.","due":"Oct 20, 2026 (Tue), passed","original":"Nov 4, 2026, Alice Morgan","latest":"Nov 4, 2026, Alice Morgan","link":"https://outlook.office.com/mail/deeplink/read/AAA=","cid":"AAQkAD"}],"summary":"Inbound: 67 emails excluded (0 already replied to, 67 noise). Outbound: 0 sent emails excluded (informational, no ask)."}
```
