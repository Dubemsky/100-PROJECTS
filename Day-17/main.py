import json
import os
import threading
import time
from tkinter import font as tkfont

import customtkinter as ctk

ctk.set_appearance_mode("light")
ctk.set_default_color_theme("blue")

app = ctk.CTk()
app.title("Chatbot")
app.geometry("480x540")
app.configure(fg_color="#f3f4fb")

# ---------- colours ----------
ACCENT_COLOR = "#5b4bff"
ACCENT_HOVER = "#4a3ce6"
BACKGROUND = "#f3f4fb"
TEXT_COLOR = "#1b1a33"
MUTED_COLOR = "#9a98b8"
BORDER_COLOR = "#e4e6f6"
BOT_BUBBLE = "#ffffff"
ONLINE_GREEN = "#22c55e"

HISTORY_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "history.json")

KNOWLEDGE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "knowledge.json")

# how close a meaning has to be before the bot trusts the match (0 to 1)
MIN_SCORE = 0.5

FONT = "Arial"
for name in ["SF Pro Display", "Helvetica Neue", "Segoe UI", "Arial"]:
    if name in tkfont.families():
        FONT = name
        break


# ---------- the window ----------

header = ctk.CTkFrame(app, fg_color="#ffffff", corner_radius=0, height=76)
header.pack(fill="x")
header.pack_propagate(False)

icon = ctk.CTkLabel(
    header,
    text="✦",
    width=46,
    height=46,
    corner_radius=14,
    fg_color=ACCENT_COLOR,
    text_color="#ffffff",
    font=(FONT, 20, "bold"),
)
icon.pack(side="left", padx=(20, 12))

title_box = ctk.CTkFrame(header, fg_color="transparent")
title_box.pack(side="left")

title = ctk.CTkLabel(
    title_box, text="Chatbot", font=(FONT, 19, "bold"), text_color=TEXT_COLOR
)
title.pack(anchor="w")

status = ctk.CTkLabel(
    title_box,
    text="●  Loading...",
    font=(FONT, 12),
    text_color=MUTED_COLOR,
)
status.pack(anchor="w")

divider = ctk.CTkFrame(app, fg_color=BORDER_COLOR, corner_radius=0, height=1)
divider.pack(fill="x")

chat_area = ctk.CTkScrollableFrame(
    app,
    fg_color="transparent",
    scrollbar_fg_color="transparent",
    scrollbar_button_color=BACKGROUND,
    scrollbar_button_hover_color=BACKGROUND,
)
chat_area.pack(fill="both", expand=True, padx=14, pady=(6, 0))

hint = ctk.CTkLabel(
    chat_area,
    text="Send a message to start the chat",
    font=(FONT, 13),
    text_color=MUTED_COLOR,
)
hint.pack(pady=(40, 0))

input_bar = ctk.CTkFrame(
    app,
    fg_color="#ffffff",
    corner_radius=28,
    border_width=1,
    border_color=BORDER_COLOR,
)
input_bar.pack(fill="x", padx=16, pady=16)

send_button = ctk.CTkButton(
    input_bar,
    text="↑",
    width=44,
    height=44,
    corner_radius=15,
    font=(FONT, 22, "bold"),
    fg_color=ACCENT_COLOR,
    hover_color=ACCENT_HOVER,
    command=lambda: send_message(),
)
send_button.pack(side="right", padx=(0, 6), pady=6)

message_box = ctk.CTkEntry(
    input_bar,
    placeholder_text="Type a message...",
    placeholder_text_color=MUTED_COLOR,
    height=46,
    border_width=0,
    corner_radius=0,
    font=(FONT, 15),
    fg_color="#ffffff",
    text_color=TEXT_COLOR,
)
message_box.pack(side="left", fill="x", expand=True, padx=(18, 6), pady=5)


# ---------- showing a message on screen ----------

def add_bubble(text, who, clock_text=None):
    hint.pack_forget()

    if who == "you":
        bubble_color = ACCENT_COLOR
        words_color = "#ffffff"
        time_color = "#b9b2ff"
        side = "e"
    else:
        bubble_color = BOT_BUBBLE
        words_color = TEXT_COLOR
        time_color = MUTED_COLOR
        side = "w"

    bubble = ctk.CTkFrame(
        chat_area,
        fg_color=bubble_color,
        corner_radius=10,
        border_width=0 if who == "you" else 1,
        border_color=BORDER_COLOR,
    )
    bubble.pack(anchor=side, pady=2, padx=4)

    words = ctk.CTkLabel(
        bubble,
        text=text,
        wraplength=280,
        justify="left",
        font=(FONT, 14),
        text_color=words_color,
    )
    words.grid(row=0, column=0, sticky="w", padx=(11, 4), pady=6)

    clock = ctk.CTkLabel(
        bubble,
        text=clock_text or time.strftime("%H:%M"),
        font=(FONT, 10),
        text_color=time_color,
    )
    clock.grid(row=0, column=1, sticky="s", padx=(0, 8), pady=(0, 5))

    app.after(50, lambda: chat_area._parent_canvas.yview_moveto(1.0))

    return words


# ---------- STEP 3: MEMORY ----------

def load_history():
    if not os.path.exists(HISTORY_FILE):
        return []

    try:
        with open(HISTORY_FILE, "r") as file:
            return json.load(file)
    except json.JSONDecodeError:
        return []


def show_old_messages():
    for message in load_history():
        clock_text = message["time"][11:16]
        add_bubble(message["text"], message["who"], clock_text)


# ---------- STEP 4: UNDERSTANDING ----------

model = None
util = None
example_sentences = []
example_answers = []
example_numbers = None


def load_knowledge():
    with open(KNOWLEDGE_FILE, "r") as file:
        return json.load(file)


def load_model():
    global model, util, example_numbers

    # this import is slow, so it waits until the window is already on screen
    from sentence_transformers import SentenceTransformer, util as st_util

    util = st_util

    try:
        # use the copy already on this computer, no internet needed
        model = SentenceTransformer("all-MiniLM-L6-v2", local_files_only=True)
    except Exception:
        model = SentenceTransformer("all-MiniLM-L6-v2")

    for topic in load_knowledge():
        for example in topic["examples"]:
            example_sentences.append(example)
            example_answers.append(topic["answer"])

    example_numbers = model.encode(example_sentences)


loading_error = None


def load_model_in_background():
    global loading_error
    try:
        load_model()
    except Exception as error:
        loading_error = error


def check_if_ready():
    if loading_error is not None:
        status.configure(text="●  Couldn't load the model", text_color="#ef4444")
    elif example_numbers is None:
        app.after(200, check_if_ready)
    else:
        status.configure(text="●  Online", text_color=ONLINE_GREEN)
        message_box.configure(state="normal")  # unlock first: a locked box ignores a new hint
        message_box.configure(placeholder_text="Type a message...")
        send_button.configure(state="normal")
        message_box.focus()


def understand(message):
    message_numbers = model.encode(message)
    scores = util.cos_sim(message_numbers, example_numbers)[0]

    best = int(scores.argmax())
    best_score = float(scores[best])

    if best_score < MIN_SCORE:
        return None, best_score

    return example_answers[best], best_score


# ---------- STEP 2: STORAGE ----------

def save_message(who, text):
    history = load_history()

    history.append(
        {
            "who": who,
            "text": text,
            "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
    )

    with open(HISTORY_FILE, "w") as file:
        json.dump(history, file, indent=2)


# ---------- STEP 5: THE OUTPUT ----------

thinking = False


def show_reply(answer):
    save_message("bot", answer)

    words = add_bubble("", "bot")
    typed = []

    def type_next_letter(position):
        global thinking
        if position == len(answer):
            thinking = False
            message_box.focus()
            return

        typed.append(answer[position])
        words.configure(text="".join(typed))
        chat_area._parent_canvas.yview_moveto(1.0)
        app.after(25, lambda: type_next_letter(position + 1))

    type_next_letter(0)


def show_thinking(answer):
    global thinking
    thinking = True
    hint.pack_forget()

    bubble = ctk.CTkFrame(
        chat_area,
        fg_color=BOT_BUBBLE,
        corner_radius=10,
        border_width=1,
        border_color=BORDER_COLOR,
    )
    bubble.pack(anchor="w", pady=2, padx=4)

    dots = []
    for number in range(3):
        dot = ctk.CTkLabel(bubble, text="●", font=(FONT, 12), text_color="#d6d8ee")
        dot.grid(row=0, column=number, padx=(12 if number == 0 else 2, 12 if number == 2 else 2), pady=9)
        dots.append(dot)

    app.after(50, lambda: chat_area._parent_canvas.yview_moveto(1.0))

    def animate(step):
        if step == 4:
            bubble.destroy()
            show_reply(answer)
            return

        for number, dot in enumerate(dots):
            dot.configure(text_color=MUTED_COLOR if number == step % 3 else "#d6d8ee")

        app.after(250, lambda: animate(step + 1))

    animate(0)


# ---------- STEP 1: THE INPUT ----------

def send_message():
    if thinking:
        return

    message = message_box.get().strip()
    if message == "":
        return

    add_bubble(message, "you")
    save_message("you", message)
    message_box.delete(0, "end")

    if example_numbers is None:
        return

    answer, score = understand(message)

    if answer is None:
        answer = "I don't know that one yet. Try asking me something else."

    show_thinking(answer)


show_old_messages()

message_box.bind("<Return>", lambda event: send_message())
message_box.focus()

message_box.configure(state="disabled", placeholder_text="Loading, one moment...")
send_button.configure(state="disabled")

threading.Thread(target=load_model_in_background, daemon=True).start()
check_if_ready()

app.mainloop()
