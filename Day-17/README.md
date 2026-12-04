# Day 17 — Chatbot

A desktop chatbot built with `customtkinter`. It understands what you mean, not just the exact words you type, and it runs entirely on your computer with no API and no account.

1. Type a message and press Send (or Enter) — your message shows up as a bubble on the right
2. The bot turns your message into numbers that stand for its meaning, using the small `all-MiniLM-L6-v2` model through `sentence-transformers`, and compares it with the example sentences in `knowledge.json`
3. The closest meaning picks the answer. If nothing is close enough (a score below 0.5), the bot says it doesn't know that one yet
4. Three dots show for a moment, then the reply is typed out one letter at a time
5. Every message is saved in `history.json` with who said it, the text, and the time, and the saved chat is loaded back when you reopen the app (this file is not pushed to GitHub, so everyone starts with a fresh chat)
6. To teach the bot something new, add a topic to `knowledge.json` with a few example sentences and one answer — no code changes needed

The first time you run it, the model (about 90 MB) is downloaded, so you need an internet connection once. After that it works offline. While the model loads, the header shows "Loading..." — you can read and scroll the chat, but you can't send a message yet.

## How to run

Make sure you've completed the [setup steps](../README.md#setup) in the root folder first, then:

```
python3 main.py
```
