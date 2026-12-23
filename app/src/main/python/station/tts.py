"""Natural speaking voice for the chat assistant (optional).

When a voice service is set up in Settings, the assistant's speech is made by a neural voice instead of the
browser's built-in one, which sounds far more human. Audio is cached on disk, so each sentence is only paid for once.
Supported: Azure Speech (has South African English voices), Google Cloud Text-to-Speech, OpenAI, ElevenLabs.
Nothing is sent anywhere unless a provider and key are saved in Settings."""
import base64, hashlib, os, re
from xml.sax.saxutils import escape
from .db import cfg

PROVIDERS = {"azure": "Azure Speech", "google": "Google Cloud Text-to-Speech", "openai": "OpenAI", "elevenlabs": "ElevenLabs"}
DEFAULT_VOICE = {"azure": "en-ZA-LeahNeural", "google": "en-GB-Neural2-A", "openai": "nova", "elevenlabs": "EXAVITQu4vr4xnSDxMaL"}


def enabled():
    return cfg("tts_provider") in PROVIDERS and bool(cfg("tts_key"))


def _post(url, **kw):
    import requests
    r = requests.post(url, timeout=15, **kw)
    r.raise_for_status()
    return r


def synth(text, cache_dir):
    """Return mp3 bytes for text, or raise. Cached by provider+voice+text."""
    prov, voice = cfg("tts_provider"), (cfg("tts_voice") or "").strip() or DEFAULT_VOICE.get(cfg("tts_provider"), "")
    key = hashlib.sha256(f"{prov}|{voice}|{text}".encode()).hexdigest()[:40]
    os.makedirs(cache_dir, exist_ok=True)
    path = os.path.join(cache_dir, key + ".mp3")
    if os.path.exists(path):
        return open(path, "rb").read()
    k = cfg("tts_key")
    if prov == "azure":
        region = (cfg("tts_region") or "southafricanorth").strip()
        lang = "-".join(voice.split("-")[:2]) or "en-ZA"
        ssml = f"<speak version='1.0' xml:lang='{lang}'><voice name='{escape(voice)}'><prosody rate='-4%'>{escape(text)}</prosody></voice></speak>"
        r = _post(f"https://{region}.tts.speech.microsoft.com/cognitiveservices/v1", data=ssml.encode("utf-8"),
                  headers={"Ocp-Apim-Subscription-Key": k, "Content-Type": "application/ssml+xml", "X-Microsoft-OutputFormat": "audio-24khz-48kbitrate-mono-mp3", "User-Agent": "StationAssistant"})
        audio = r.content
    elif prov == "google":
        lang = "-".join(voice.split("-")[:2]) or "en-GB"
        r = _post("https://texttospeech.googleapis.com/v1/text:synthesize", params={"key": k},
                  json={"input": {"text": text}, "voice": {"languageCode": lang, "name": voice}, "audioConfig": {"audioEncoding": "MP3", "speakingRate": 0.96}})
        audio = base64.b64decode(r.json()["audioContent"])
    elif prov == "openai":
        r = _post("https://api.openai.com/v1/audio/speech", headers={"Authorization": "Bearer " + k},
                  json={"model": "tts-1", "voice": voice, "input": text, "response_format": "mp3"})
        audio = r.content
    elif prov == "elevenlabs":
        r = _post(f"https://api.elevenlabs.io/v1/text-to-speech/{voice}", headers={"xi-api-key": k, "Accept": "audio/mpeg"},
                  json={"text": text, "model_id": "eleven_turbo_v2_5"})
        audio = r.content
    else:
        raise RuntimeError("no provider")
    if not audio or len(audio) < 200:
        raise RuntimeError("empty audio")
    open(path, "wb").write(audio)
    return audio


def clean(text):
    t = re.sub(r"\*\*", "", text or "")
    t = re.sub(r"^- ", "", t, flags=re.M)
    t = re.sub(r"\bK(\d+(?:,\d{3})*(?:\.\d+)?)", r"\1 kwacha", t)
    def tm(m):
        h, mi = int(m.group(1)), m.group(2)
        return f"{h % 12 or 12}{'' if mi == '00' else ' ' + mi} {'AM' if h < 12 else 'PM'}"
    t = re.sub(r"\b0?(\d{1,2}):(\d{2})\b", tm, t)
    t = re.sub(r"\s*[\u00b7|]\s*", ", ", t)
    t = re.sub(r"\n+", ". ", t)
    return re.sub(r"\s+", " ", t).strip()[:450]
