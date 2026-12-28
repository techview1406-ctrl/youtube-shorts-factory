import base64
import json
import math
import os
import shutil
import subprocess
import time
import urllib.parse
import requests
from gtts import gTTS

# ==========================================
# اپنے چینل کی برینڈنگ اور وائس سیٹنگز
# ==========================================
CHANNEL_NAME = "@eols"          # یہاں اپنے چینل کا نام یا ہینڈل لکھیں
GEMINI_TTS_MODEL = "gemini-3.8-flash-tts"
GEMINI_VOICE = "Puck"                   # دیگر آوازیں: Charon, Kore, Fenrir, Aoede
VOICE_SPEED = "+18%"                    # بیک اپ edge-tts کے لیے رفتار

def download_image(prompt, output_path, fallback_path=None):
    api_key = os.environ.get("GEMINI_API_KEY")
    clean_prompt = f"{prompt}, vertical 9:16 portrait, cinematic lighting, 8k, ultra realistic, dramatic atmosphere, no text"

    # 1. پہلے Gemini API Key (Imagen 3) سے ہائی کوالٹی تصویر بنوائیں
    if api_key:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/imagen-3.0-generate-002:predict?key={api_key}"
        payload = {
            "instances": [{"prompt": clean_prompt}],
            "parameters": {
                "sampleCount": 1,
                "aspectRatio": "9:16"
            }
        }
        try:
            r = requests.post(url, json=payload, timeout=60)
            if r.status_code == 200:
                img_b64 = r.json()["predictions"][0]["bytesBase64Encoded"]
                with open(output_path, "wb") as f:
                    f.write(base64.b64decode(img_b64))
                print("High-quality Gemini Imagen image generated!")
                time.sleep(2)
                return True
            else:
                print(f"Gemini Imagen Error ({r.status_code}): {r.text}")
        except Exception as e:
            print(f"Gemini Imagen failed: {e}")

    # 2. بیک اپ 1: Pollinations AI
    print("Switching to Pollinations image backup...")
    short_prompt = prompt[:150]
    encoded = urllib.parse.quote(f"{short_prompt}, vertical 9:16, cinematic lighting, 8k, ultra detailed")
    pol_url = f"https://image.pollinations.ai/prompt/{encoded}?width=1080&height=1920&nologo=true"
    headers = {"User-Agent": "Mozilla/5.0"}

    for attempt in range(3):
        try:
            r = requests.get(pol_url, headers=headers, timeout=60)
            if r.status_code == 200 and len(r.content) > 5000:
                with open(output_path, "wb") as f:
                    f.write(r.content)
                time.sleep(2)
                return True
        except Exception as e:
            print(f"Pollinations retry {attempt+1}: {e}")
            time.sleep(3)

    # 3. بیک اپ 2: Picsum
    try:
        r = requests.get("https://picsum.photos/1080/1920", headers=headers, timeout=30)
        if r.status_code == 200 and len(r.content) > 5000:
            with open(output_path, "wb") as f:
                f.write(r.content)
            return True
    except Exception:
        pass

    # 4. بیک اپ 3: پچھلے سین کی تصویر
    if fallback_path and os.path.exists(fallback_path):
        shutil.copy(fallback_path, output_path)
        return True

    raise Exception(f"Failed to generate image for: {prompt}")

def generate_audio(text, voice, output_path):
    api_key = os.environ.get("GEMINI_API_KEY")

    # 1. پہلے Gemini TTS سے نیچرل اور تیز آواز بنوائیں (زبان خود پہچانے گا)
    if api_key:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_TTS_MODEL}:generateContent?key={api_key}"
        payload = {
            "contents": [{
                "parts": [{
                    "text": f"Speak in a natural, energetic, fast-paced YouTube Shorts storyteller tone: {text}"
                }]
            }],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {
                    "voiceConfig": {
                        "prebuiltVoiceConfig": {
                            "voiceName": GEMINI_VOICE
                        }
                    }
                }
            }
        }
        try:
            r = requests.post(url, json=payload, timeout=60)
            if r.status_code == 200:
                part = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]
                audio_bytes = base64.b64decode(part["data"])
                mime_type = part.get("mimeType", "audio/L16")

                if "L16" in mime_type or "pcm" in mime_type.lower():
                    raw_pcm = "raw_" + output_path + ".pcm"
                    with open(raw_pcm, "wb") as f:
                        f.write(audio_bytes)
                    subprocess.run([
                        "ffmpeg", "-y", "-f", "s16le", "-ar", "24000", "-ac", "1",
                        "-i", raw_pcm, "-af", "atempo=1.12", output_path
                    ], check=True)
                else:
                    raw_file = "raw_" + output_path
                    with open(raw_file, "wb") as f:
                        f.write(audio_bytes)
                    subprocess.run([
                        "ffmpeg", "-y", "-i", raw_file, "-af", "atempo=1.12", output_path
                    ], check=True)

                print("Natural Gemini TTS audio generated!")
                return
            else:
                print(f"Gemini TTS Error ({r.status_code}): {r.text}")
        except Exception as e:
            print(f"Gemini TTS failed: {e}")

    # 2. بیک اپ 1: edge-tts (پاکستانی اردو)
    urdu_voice = "ur-PK-AsadNeural"
    for attempt in range(2):
        try:
            subprocess.run([
                "edge-tts",
                f"--voice={urdu_voice}",
                f"--rate={VOICE_SPEED}",
                "--text", text,
                "--write-media", output_path
            ], check=True)
            if os.path.exists(output_path) and os.path.getsize(output_path) > 1000:
                print("Backup edge-tts Urdu audio generated!")
                return
        except Exception as e:
            print(f"edge-tts attempt {attempt+1} failed: {e}")
            time.sleep(2)

    # 3. بیک اپ 2: gTTS
    print("Switching to fast Urdu gTTS backup...")
    raw_path = "raw_" + output_path
    tts = gTTS(text=text, lang="ur")
    tts.save(raw_path)
    subprocess.run([
        "ffmpeg", "-y", "-i", raw_path, "-filter:a", "atempo=1.18", output_path
    ], check=True)

def get_audio_duration(audio_path):
    result = subprocess.run([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        audio_path
    ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
    return float(result.stdout.strip())

def format_srt_time(seconds):
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int((seconds - int(seconds)) * 1000)
    return f"{hrs:02}:{mins:02}:{secs:02},{millis:03}"

def create_srt(text, duration, srt_path):
    words = text.split()
    chunk_size = 4
    chunks = [" ".join(words
