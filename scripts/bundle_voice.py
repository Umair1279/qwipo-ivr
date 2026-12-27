"""Pre-generate audio for every predictable prompt and store it in backend/voice_cache/ so deploys
never pay to regenerate it. Run locally with SARVAM_API_KEY in .env:

    TTS_PREFETCH=0 .venv/bin/python scripts/bundle_voice.py
"""
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("DATABASE_PATH", os.path.join(tempfile.mkdtemp(), "bundle.db"))

from backend import app as app_module, db, tts  # noqa: E402  (app loads .env)

app_module._load_dotenv()
db.init_db()
if not tts.sarvam_enabled():
    sys.exit("SARVAM_API_KEY is not set (put it in .env)")
sig = tts.voice_signature("sarvam")
dest = os.path.join(tts.BUNDLED_DIR, sig)
os.makedirs(dest, exist_ok=True)
wanted = {tts.clip_key(lang, text): (lang, text) for lang, text in app_module.engine.warmup_texts()}
src = sys.argv[1] if len(sys.argv) > 1 else None  # optional: an existing cache folder to reuse
made = reused = 0
for key, (lang, text) in wanted.items():
    out = os.path.join(dest, f"{key}.mp3")
    if os.path.exists(out):
        continue
    if src and os.path.exists(os.path.join(src, f"{key}.mp3")):
        shutil.copy(os.path.join(src, f"{key}.mp3"), out)
        reused += 1
        continue
    data = tts._sarvam(lang, text)
    with open(out, "wb") as f:
        f.write(data)
    made += 1
stale = [f for f in os.listdir(dest) if f[:-4] not in wanted]
for f in stale:
    os.remove(os.path.join(dest, f))
print(f"{len(wanted)} clips in {dest}: {made} generated, {reused} reused, {len(stale)} stale removed")
