from telegram.ext import Updater, MessageHandler, Filters
import os, subprocess, json, re
from indic_transliteration import sanscript
from indic_transliteration.sanscript import transliterate

# ================= CONFIG =================
BOT_TOKEN = "7763491161:AAFuQIodY9PdblyjEA6ORdiim43_2QPFxLA"
GROUP_SIZE = 2        # 🔥 1 line = 2 words
MODEL = "medium"      # BEST accuracy (change to small if slow)
BASE_DIR = "downloads"

INPUT_AUDIO = os.path.join(BASE_DIR, "input.mp3")
WHISPER_JSON = os.path.join(BASE_DIR, "input.json")
OUTPUT_SRT = os.path.join(BASE_DIR, "captions_2word.srt")
OUTPUT_JSX = os.path.join(BASE_DIR, "captions_2word.jsx")
# ========================================

# ---------- HINGLISH FIX DICTIONARY ----------
HINGLISH_FIXES = {
    "sbaskrapa": "subscribe",
    "subskraib": "subscribe",
    "sabscribe": "subscribe",
    "cala": "chala",
    "calo": "chalo",
    "apa": "aap",
    "ap": "aap",
    "neksa": "next",
    "pata": "part",
    "laik": "like",
    "folow": "follow",
    "vido": "video",
    "aj": "aaj",
    "me": "mein"
}

# ---------- CLEAN ----------
def clean(text):
    text = text.lower()
    text = re.sub(r"[^a-zA-Z ]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text

# ---------- WORD PROCESS ----------
def process_word(word, lang=None):
    """
    Hindi  → Hinglish
    English → keep
    Mixed → clean
    """
    word = word.strip()

    # English detection (simple & effective)
    if re.match(r"^[a-zA-Z]+$", word):
        return word.lower()

    # Hindi → Hinglish
    try:
        raw = transliterate(word, sanscript.DEVANAGARI, sanscript.HK)
        text = clean(raw)
    except:
        text = clean(word)

    # Dictionary correction
    return HINGLISH_FIXES.get(text, text)

# ---------- TIME FORMAT ----------
def sec_to_srt(t):
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = int(t % 60)
    ms = int((t - int(t)) * 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"

# ---------- JSX GENERATOR ----------
def generate_jsx(captions, output_file):
    lines = [
        "(function(){",
        "var comp=app.project.activeItem;",
        "if(!(comp instanceof CompItem)){alert('Select a composition');return;}",
        "app.beginUndoGroup('Auto Captions');"
    ]

    for c in captions:
        text = c["text"].replace('"', '\\"')
        lines.extend([
            f'var l=comp.layers.addText("{text}");',
            f'l.startTime={c["start"]};',
            f'l.outPoint={c["end"]};',
            "var t=l.property('Source Text').value;",
            "t.fontSize=70;",
            "t.justification=ParagraphJustification.CENTER_JUSTIFY;",
            "l.property('Source Text').setValue(t);",
            "l.property('Position').setValue([comp.width/2,comp.height*0.85]);"
        ])

    lines.extend(["app.endUndoGroup();","})();"])

    with open(output_file, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

# ---------- BOT HANDLER ----------
def handle_file(update, context):
    msg = update.message
    file = msg.audio or msg.voice or msg.video

    if not file:
        msg.reply_text("❌ Send audio / voice / video")
        return

    os.makedirs(BASE_DIR, exist_ok=True)
    context.bot.get_file(file.file_id).download(INPUT_AUDIO)

    msg.reply_text("🎧 Processing audio…")

    whisper_cmd = [
        "python", "-m", "whisper",
        INPUT_AUDIO,
        "--model", MODEL,
        "--task", "transcribe",
        "--word_timestamps", "True",
        "--output_format", "json",
        "--output_dir", BASE_DIR
    ]

    subprocess.run(whisper_cmd, check=True)

    with open(WHISPER_JSON, "r", encoding="utf-8") as f:
        data = json.load(f)

    words = []
    for seg in data.get("segments", []):
        words.extend(seg.get("words", []))

    captions = []
    i = 0
    while i < len(words):
        group = words[i:i + GROUP_SIZE]
        text = " ".join(process_word(w["word"]) for w in group)
        captions.append({
            "text": text,
            "start": group[0]["start"],
            "end": group[-1]["end"]
        })
        i += GROUP_SIZE

    # ---- SRT ----
    with open(OUTPUT_SRT, "w", encoding="utf-8") as f:
        for i, c in enumerate(captions, 1):
            f.write(f"{i}\n{sec_to_srt(c['start'])} --> {sec_to_srt(c['end'])}\n{c['text']}\n\n")

    # ---- JSX ----
    generate_jsx(captions, OUTPUT_JSX)

    msg.reply_text("✅ Captions ready (SRT + JSX)")
    context.bot.send_document(msg.chat_id, open(OUTPUT_SRT, "rb"))
    context.bot.send_document(msg.chat_id, open(OUTPUT_JSX, "rb"))

# ---------- RUN ----------
updater = Updater(BOT_TOKEN, use_context=True)
updater.dispatcher.add_handler(
    MessageHandler(Filters.audio | Filters.voice | Filters.video, handle_file)
)

updater.start_polling()
print("🤖 Bot running…")
updater.idle()
