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
    chunks = [" ".join(words[i:i + chunk_size]) for i in range(0, len(words), chunk_size)]
    if not chunks:
        chunks = [text]

    chunk_dur = duration / len(chunks)
    with open(srt_path, "w", encoding="utf-8") as f:
        for idx, chunk in enumerate(chunks):
            start = format_srt_time(idx * chunk_dur)
            end = format_srt_time((idx + 1) * chunk_dur)
            f.write(f"{idx + 1}\n{start} --> {end}\n{chunk}\n\n")

def create_whoosh_sfx(output_path="whoosh.mp3"):
    if os.path.exists(output_path):
        return output_path
    subprocess.run([
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", "anoisesrc=d=0.45:c=pink:a=0.25",
        "-af", "lowpass=f=1100,afade=t=in:st=0:d=0.22,afade=t=out:st=0.22:d=0.23",
        output_path
    ], check=True)
    return output_path

def main():
    with open("scenes.json", "r", encoding="utf-8") as f:
        data = json.load(f)

    voice = data.get("voice", "ur-PK-AsadNeural")
    scenes = data.get("scenes", [])
    clip_files = []
    clip_durations = []
    last_good_img = None
    whoosh_file = create_whoosh_sfx()

    for i, scene in enumerate(scenes):
        img_path = f"scene_{i}.jpg"
        audio_path = f"scene_{i}.mp3"
        mixed_audio = f"mixed_{i}.mp3"
        srt_path = f"scene_{i}.srt"
        clip_path = f"scene_{i}.mp4"

        print(f"Processing Scene {i+1}...")
        download_image(scene["imagePrompt"], img_path, fallback_path=last_good_img)
        last_good_img = img_path
        generate_audio(scene["narration"], voice, audio_path)

        duration = get_audio_duration(audio_path) + 0.35
        total_frames = int(math.ceil(duration * 30))
        create_srt(scene["narration"], duration - 0.35, srt_path)

        if i > 0:
            subprocess.run([
                "ffmpeg", "-y", "-i", audio_path, "-i", whoosh_file,
                "-filter_complex", "[0:a]apad=pad_dur=0.35[a0];[a0][1:a]amix=inputs=2:duration=first:dropout_transition=0[out]",
                "-map", "[out]", "-ar", "44100", "-ac", "2", mixed_audio
            ], check=True)
        else:
            subprocess.run([
                "ffmpeg", "-y", "-i", audio_path,
                "-af", "apad=pad_dur=0.35", "-ar", "44100", "-ac", "2", mixed_audio
            ], check=True)

        if i % 3 == 0:
            zoom_expr = "min(zoom+0.0018,1.25)"
            x_expr = "iw/2-(iw/zoom/2)"
        elif i % 3 == 1:
            zoom_expr = "if(lte(zoom,1.0),1.25,max(1.0,zoom-0.0018))"
            x_expr = "iw/2-(iw/zoom/2)"
        else:
            zoom_expr = "1.18"
            x_expr = "min(max(0,(iw-iw/zoom)*on/duration),iw-iw/zoom)"

        subtitle_style = (
            "FontName=Noto Sans Arabic,FontSize=20,Bold=1,PrimaryColour=&H0000FFFF,"
            "OutlineColour=&H00000000,BackColour=&H80000000,BorderStyle=1,Outline=2.5,Shadow=1,"
            "Alignment=2,MarginV=60"
        )

        vf_filter = (
            f"scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
            f"eq=contrast=1.08:saturation=1.18,"
            f"zoompan=z='{zoom_expr}':x='{x_expr}':y='ih/2-(ih/zoom/2)':d={total_frames}:s=1080x1920:fps=30,"
            f"vignette=PI/4,"
            f"drawtext=text='{CHANNEL_NAME}':fontsize=38:fontcolor=white@0.75:x=(w-text_w)/2:y=110:shadowcolor=black@0.8:shadowx=2:shadowy=2,"
            f"subtitles={srt_path}:force_style='{subtitle_style}'"
        )

        subprocess.run([
            "ffmpeg", "-y",
            "-loop", "1", "-i", img_path,
            "-i", mixed_audio,
            "-vf", vf_filter,
            "-c:v", "libx264", "-preset", "fast",
            "-c:a", "aac", "-b:a", "192k",
            "-pix_fmt", "yuv420p",
            "-t", str(duration),
            clip_path
        ], check=True)

        clip_files.append(clip_path)
        clip_durations.append(duration)

    trans_dur = 0.35
    transitions = ["slideleft", "fade", "wipeup", "smoothright"]
    inputs = []
    for clip in clip_files:
        inputs.extend(["-i", clip])

    filter_parts = []
    v_curr = "[0:v]"
    a_curr = "[0:a]"
    offset = clip_durations[0] - trans_dur

    for idx in range(1, len(clip_files)):
        t_name = transitions[(idx - 1) % len(transitions)]
        v_next = f"[v{idx}]"
        a_next = f"[a{idx}]"
        filter_parts.append(f"{v_curr}[{idx}:v]xfade=transition={t_name}:duration={trans_dur}:offset={offset:.2f}{v_next}")
        filter_parts.append(f"{a_curr}[{idx}:a]acrossfade=d={trans_dur}{a_next}")
        v_curr = v_next
        a_curr = a_next
        offset += clip_durations[idx] - trans_dur

    raw_output = "raw_output.mp4"
    if len(clip_files) > 1:
        subprocess.run([
            "ffmpeg", "-y", *inputs,
            "-filter_complex", ";".join(filter_parts),
            "-map", v_curr, "-map", a_curr,
            "-c:v", "libx264", "-preset", "fast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k",
            raw_output
        ], check=True)
    else:
        shutil.copy(clip_files[0], raw_output)

    # ریپو میں سے bgm اور logo کی فائل خودکار ڈھونڈنا (چاہے نام بڑے یا چھوٹے حروف میں ہو)
    def find_asset(prefix, exts):
        for fname in os.listdir("."):
            low = fname.lower()
            if low.startswith(prefix) and any(low.endswith(ext) for ext in exts):
                return fname
        return None

    bgm_file = find_asset("bgm", [".mp3", ".wav", ".m4a"])
    if bgm_file:
        print(f"Adding background music: {bgm_file}")
        subprocess.run([
            "ffmpeg", "-y", "-i", raw_output, "-stream_loop", "-1", "-i", bgm_file,
            "-filter_complex", "[1:a]volume=0.18[bg];[0:a][bg]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]",
            "-map", "0:v", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "output.mp4"
        ], check=True)
    else:
        print("WARNING: No bgm file found in repo!")
        shutil.copy(raw_output, "output.mp4")

    logo_file = find_asset("logo", [".png", ".jpg", ".jpeg", ".webp"])
    if logo_file:
        print(f"Adding channel logo: {logo_file}")
        shutil.move("output.mp4", "temp_no_logo.mp4")
        subprocess.run([
            "ffmpeg", "-y", "-i", "temp_no_logo.mp4", "-i", logo_file,
            "-filter_complex", "[1:v]scale=150:-1[lg];[0:v][lg]overlay=W-w-40:40",
            "-c:a", "copy", "output.mp4"
        ], check=True)
    else:
        print("WARNING: No logo file found in repo!")

    print("Final Gemini Pro output.mp4 created successfully!")

if __name__ == "__main__":
    main()
