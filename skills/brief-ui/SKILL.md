---
name: brief-ui
description: Makes the Outlook action board as HTML from one JSON file with one script, for the chat (a page shown to the user) and, later, for an emailed brief (email safe). Use it in a chat after the board is written (Step 9). Ignore N, Undo N, Redo N and the emailed brief are not available in this version. Never write the board HTML by hand.
---

# Brief UI

The script makes the HTML. You write only the JSON, once per run. The email and the chat board use the same cards and sections, so they look alike. The file board.json always holds the board that is on screen in chat.

## Draw the board in chat (Step 9, chat only)

1. Write the board as one JSON object to board.json in the run folder (TRIAGE_WORKDIR). The keys are in references/data_schema.md. Put the number of items that the filter of the skill ignore-actions left out in hidden. Write vipLine as plain text with no markdown marks and no semicolons. Put the conversationId of every card in cid. Put the key message's webLink (fetched in Step 1) in link, so the chat board can show its Open in Outlook button. Leave chatId out, there is no chat link in this version.
2. Run: python3 scripts/render.py board.json action-board.html --mode chat --view-only --design phases, with both files in the run folder. Always add --view-only and --design phases in this version. --design phases draws the light board page: a side panel of six KPI pills that jump to six sections, compact cards with Details, an arrow button that opens the mail, and a bottom bar with the next card. It has no Select, Ignore or Re-write controls. --view-only: it hides the Select, Ignore and Re-write controls that need write access. It writes the page and prints one line of JSON: cards, sections, ignored, hidden, labeled, dropped, buttons, numbers (the number, subject and section of every card) and bytes. On a structural error it prints "error: PATH: MESSAGE" and exits with code 2.
3. Compare the line with the JSON: cards equals the cards of must, waitingYou, waiting and review together. The numbers list is the numbering of the board for Ignore N and Undo N.
4. Show the board with the section Serve the board below. In Claude Code the board is only ever a page served by board_server.py. Never paste, print, retype or inline its HTML in the reply, never show it as an HTML artifact, and never give a data: or file: address. In a chat that cannot run commands, give the path of action-board.html and nothing else. Do not write the markdown board in the reply.
5. When the script exits with code 3 it printed the rows it refused and did not draw the page. A line that starts with ask is a greeting means that card's ask is only a salutation: write the request itself and run the command again. For the other rows the completeness gate refused, look at each listed row again, add its card to board.json or a valid reason (a code, a colon and the words) to classified.json, and run the same command again. Never write the markdown board to get around it. When the script exits with code 2 or the page cannot be shown, show the board in markdown as the skill board-layout says, and say nothing about the script.

## Serve the board (Claude Code, required)

STRICT RULE: in Claude Code every run ends with the board served by board_server.py, whether or not the reader asked for an interactive board. The served page is the only accepted output. HTML in the chat reply, an HTML artifact and a markdown board are all wrong. Run step 2 above first, because render.py runs the completeness gate and the structural check, and serve only after it exits with code 0. The run folder must hold board.json, written as in step 1 above. The page has one-click Ignore and Undo and the draft editor.

1. Start the server in the background: python3 scripts/board_server.py --workdir "$TRIAGE_WORKDIR". Read the first line it prints. It is one JSON object with url, port and pid.
2. Open that url in the browser pane. The page now has a Select box on every card, an Ignore bar that shows the chosen numbers (for example "Ignore 3, 5"), and an Ignored list with Undo. Tell the reader this. Say plainly that Ignore hides cards on the board only and nothing in Outlook changes.
3. The server saves every Ignore and Undo to the local data file, not to board.json. It is ~/.claude/evince-email-triage/data.json (or the file named by BOARD_DATA). Each run applies that list first, so an ignored card stays hidden in later runs. Drafts are saved there too. Typed commands (render.py --ignore 3 or --undo 3) still change board.json only; tell the reader to reload the page after one.
4. When the reader is done, stop the server: send POST /quit with the header X-Board-Token set to the t value in the url. It also stops by itself after 30 minutes with no request. Then read the data file: its ignored list is the final state.
5. If the url does not open in the pane, give the url to the reader to open in a browser on this computer. Your closing message gives the url, one line of what the board holds and nothing else of the page. If the server cannot start, say so in one line with its error, give the path of action-board.html from step 2 and the typed commands. Do not write the HTML or the markdown board into the reply to make up for it.

## Build the email (not available in this version)

Sending the brief by mail needs write access. Skip this section until it is enabled.

1. Write the board as one JSON object to a file, for example board.json. The keys are in references/data_schema.md.
2. Run: python3 scripts/render.py board.json brief.html --mode email. It writes brief.html and prints one summary line: cards, sections, commitment_rows, meeting_cards and bytes. On a structural error it prints "error: PATH: MESSAGE" and exits with code 2.
3. Compare the summary with the JSON: cards equals the cards of must, waitingYou, waiting and review together, and sections gives the same number per section.
4. Use the content of brief.html unchanged as the email body, with is_html true.

The script adds an "Outlook" button on every email card that has a link. The chat board shows "Open in Outlook" on a card that has a link. Never add, change or remove a link yourself.

## Ignore, Undo and Redo, and reply drafts (not available in this version)

These need write access to the mailbox, which is not enabled. The script keeps the modes --ignore, --undo, --redo, --show-drafts and --existing-drafts for later. Do not use them now. The board has no Send button.

## Rules

- Never write, edit or shorten the HTML. Never add JavaScript, forms, iframes or external files. The email mode has no script, iframe, form or button.
- Never number the cards, work out days or counts, or add a button. The script does it.
- When the gate of the skill triage-board refused the board, board.json says gate refused and the script draws and mails nothing. Fix the rows the gate named and run the gate again.
- The script sorts the cards of each section by the earliest due date, no due date last, and on the same date VIP or topic cards first. Waiting on others puts the longest wait first.
- Escaping is done by the script. Put plain text values in the JSON. A missing value is written as "not given" by the script, never by you: when you do not have a value, omit the key or leave it empty, never write the literal text "not given" yourself. Never put a secret in a value.
- There is one board, with every section the SHOW_ settings leave on. The script writes the KPI tiles (one per section shown) and the title (Daily brief) itself, never write them. When SHOW_LEFT_OUT is no, put leftOut in hide. The script then drops the list and the summary line from both pages.
- The chat buttons send a chat message. Whether they work in Claude is not tested yet. Until then tell the user to type the command.
- Never use an em dash or a semicolon in any text.

## Resources

- scripts/render.py: the renderer, with the modes email and chat.
- scripts/components.py: the logic both modes share, including the KPI numbers.
- scripts/drafts.py: finds the reply drafts, puts them on their cards and takes the re-written text.
- scripts/chat_ui.py and scripts/email_ui.py: the chat page and the email.
- assets/: the stylesheets and the chat script.
- references/data_schema.md: the JSON contract.
