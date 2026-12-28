import json
import math
import os
import shutil
import subprocess
import time
import urllib.parse
import requests
from gtts import gTTS

def download_image(prompt, output_path, fallback_path=None):
    short_prompt = prompt[:150]
    encoded = urllib.parse.quote(f"{short_prompt}, vertical 9:16, cinematic lighting, 8k, dramatic")
    url = f"https://image.pollinations.ai/prompt/{encoded}?width=1080&height=1920&nologo=true"
    headers = {"User-Agent": "Mozilla/5.0"}

    for attempt in range(3):
        try:
            r = requests.get(url, headers=headers, timeout=60)
            if r.status_code == 200 and len(r.content) > 5000:
                with open(output_path, "wb") as f:
                    f.write(r.content)
                time.sleep(3)
                return True
        except Exception as e:
            print(f"Image retry {attempt+1}: {e}")
            time.sleep(4)

    try:
        r = requests.get("https://picsum.photos/1080/1920", headers=headers, timeout=30)
        if r.status_code == 200 and len(r.content) > 5000:
            with open(output_path, "wb") as f:
                f.write(r.content)
            return True
    except Exception:
        pass

    if fallback_path and os.path.exists(fallback_path):
        shutil.copy(fallback_path, output_path)
        return True

    raise Exception(f"Failed to download image: {prompt}")

def generate_audio(text, voice, output_path):
    for attempt in range(2):
        try:
            subprocess.run([
                "edge-tts",
                "--voice", voice,
                "--text", text,
                "--write-media", output_path
            ], check=True)
            if os.path.exists(output_path) and os.path.getsize(output_path) > 1000:
                return
        except Exception as e:
            print(f"edge-tts attempt {attempt+1} failed: {e}")
            time.sleep(3)

    print("Switching to gTTS backup...")
    lang = "ur" if voice.lower().startswith("ur") else "en"
    tts = gTTS(text=text, lang=lang)
    tts.save(output_path)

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
    chunk_size = 5  # ہر کیپشن میں 5 الفاظ تاکہ اسکرین پر صاف اور بڑے نظر آئیں
    chunks = [" ".join(words[i:i + chunk_size]) for i in range(0, len(words), chunk_size)]
    if not chunks:
        chunks = [text]

    chunk_dur = duration / len(chunks)
    with open(srt_path, "w", encoding="utf-8") as f:
        for idx, chunk in enumerate(chunks):
            start = format_srt_time(idx * chunk_dur)
            end = format_srt_time((idx + 1) * chunk_dur)
            f.write(f"{idx + 1}\n{start} --> {end}\n{chunk}\n\n")

def main():
    with open("scenes.json", "r", encoding="utf-8") as f:
        data = json.load(f)

    voice = data.get("voice", "ur-PK-AsadNeural")
    scenes = data.get("scenes", [])
    clip_files = []
    last_good_img = None

    for i, scene in enumerate(scenes):
        img_path = f"scene_{i}.jpg"
        audio_path = f"scene_{i}.mp3"
        srt_path = f"scene_{i}.srt"
        clip_path = f"scene_{i}.mp4"

        print(f"Processing Scene {i+1}...")
        download_image(scene["imagePrompt"], img_path, fallback_path=last_good_img)
        last_good_img = img_path
        generate_audio(scene["narration"], voice, audio_path)

        duration = get_audio_duration(audio_path)
        total_frames = int(math.ceil(duration * 25))
        create_srt(scene["narration"], duration, srt_path)

        # ہر سین پر باری باری Zoom-In اور Zoom-Out موشن ایفیکٹ
        if i % 2 == 0:
            zoom_expr = "min(zoom+0.0015,1.25)"
        else:
            zoom_expr = "if(lte(zoom,1.0),1.25,max(1.0,zoom-0.0015))"

        # پروفیشنل پیلے کیپشنز + موشن زوم + سینیمیٹک ویگنیٹ + فید اِن
        subtitle_style = (
            "FontName=Noto Sans Arabic,FontSize=18,PrimaryColour=&H0000FFFF,"
            "OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=1,"
            "Alignment=2,MarginV=55"
        )

        vf_filter = (
            f"scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
            f"zoompan=z='{zoom_expr}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={total_frames}:s=1080x1920:fps=25,"
            f"vignette=PI/4,"
            f"fade=t=in:st=0:d=0.4,"
            f"subtitles={srt_path}:force_style='{subtitle_style}'"
        )

        subprocess.run([
            "ffmpeg", "-y",
            "-loop", "1", "-i", img_path,
            "-i", audio_path,
            "-vf", vf_filter,
            "-c:v", "libx264", "-preset", "fast",
            "-c:a", "aac", "-b:a", "192k",
            "-pix_fmt", "yuv420p",
            "-t", str(duration),
            clip_path
        ], check=True)

        clip_files.append(clip_path)

    with open("list.txt", "w", encoding="utf-8") as f:
        for clip in clip_files:
            f.write(f"file '{clip}'\n")

    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0",
        "-i", "list.txt", "-c", "copy", "output.mp4"
    ], check=True)

    print("Pro output.mp4 created successfully!")

if __name__ == "__main__":
    main()
