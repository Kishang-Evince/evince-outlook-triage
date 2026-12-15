#!/usr/bin/env node
const fs = require('fs');
const os = require('os');
const path = require('path');

const source = path.join(__dirname, '..', 'skills');
const target = process.env.CLAUDE_SKILLS_DIR || path.join(os.homedir(), '.claude', 'skills');
const skip = new Set(['tests', '__pycache__', 'spike', 'dist']);

function copy(from, to) {
  fs.mkdirSync(to, { recursive: true });
  for (const entry of fs.readdirSync(from, { withFileTypes: true })) {
    if (skip.has(entry.name) || entry.name.endsWith('.pyc')) continue;
    const a = path.join(from, entry.name);
    const b = path.join(to, entry.name);
    if (entry.isDirectory()) copy(a, b);
    else fs.copyFileSync(a, b);
  }
}

for (const name of fs.readdirSync(source)) {
  copy(path.join(source, name), path.join(target, name));
  console.log(`installed ${name} into ${path.join(target, name)}`);
}

console.log(`
Before the first run, turn on the Microsoft 365 connector:
  1. In Claude Desktop, open Settings, then Connectors.
  2. Find Microsoft 365, click Connect, sign in with your work account and approve the read permissions.
  3. If the approval page says an admin must approve it, ask your IT admin to approve the Microsoft 365 connector.
  4. Start a new Claude Code session and ask: "Run my Outlook action board".
`);
