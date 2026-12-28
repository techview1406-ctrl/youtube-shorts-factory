import json
import os
import shutil
import subprocess
import time
import urllib.parse
import requests
from gtts import gTTS

def download_image(prompt, output_path, fallback_path=None):
    # پرامپٹ کو تھوڑا مختصر رکھیں تاکہ URL ایرر نہ آئے
    short_prompt = prompt[:150]
    encoded = urllib.parse.quote(f"{short_prompt}, vertical 9:16, cinematic lighting, 8k")
    url = f"https://image.pollinations.ai/prompt/{encoded}?width=1080&height=1920&nologo=true"
    headers = {"User-Agent": "Mozilla/5.0"}

    for attempt in range(3):
        try:
            r = requests.get(url, headers=headers, timeout=60)
            if r.status_code == 200 and len(r.content) > 5000:
                with open(output_path, "wb") as f:
                    f.write(r.content)
                time.sleep(3) # اگلی تصویر سے پہلے 3 سیکنڈ کا وقفہ
                return True
        except Exception as e:
            print(f"Image retry {attempt+1}: {e}")
            time.sleep(4)

    # بیک اپ 1: اگر Pollinations جواب نہ دے تو Picsum سے فری 9:16 تصویر لے لیں
    print("Pollinations failed, using backup image...")
    try:
        r = requests.get("https://picsum.photos/1080/1920", headers=headers, timeout=30)
        if r.status_code == 200 and len(r.content) > 5000:
            with open(output_path, "wb") as f:
                f.write(r.content)
            return True
    except Exception as e:
        print(f"Backup image failed: {e}")

    # بیک اپ 2: اگر انٹرنیٹ مسئلہ کرے تو پچھلے سین کی تصویر استعمال کر لیں
    if fallback_path and os.path.exists(fallback_path):
        shutil.copy(fallback_path, output_path)
        return True

    raise Exception(f"Failed to download image for prompt: {prompt}")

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

def main():
    with open("scenes.json", "r", encoding="utf-8") as f:
        data = json.load(f)

    voice = data.get("voice", "en-US-AndrewNeural")
    scenes = data.get("scenes", [])
    clip_files = []
    last_good_img = None

    for i, scene in enumerate(scenes):
        img_path = f"scene_{i}.jpg"
        audio_path = f"scene_{i}.mp3"
        clip_path = f"scene_{i}.mp4"

        print(f"Processing Scene {i+1}...")
        download_image(scene["imagePrompt"], img_path, fallback_path=last_good_img)
        last_good_img = img_path
        generate_audio(scene["narration"], voice, audio_path)

        subprocess.run([
            "ffmpeg", "-y",
            "-loop", "1", "-i", img_path,
            "-i", audio_path,
            "-c:v", "libx264", "-tune", "stillimage",
            "-c:a", "aac", "-b:a", "192k",
            "-pix_fmt", "yuv420p",
            "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920",
            "-shortest", clip_path
        ], check=True)

        clip_files.append(clip_path)

    with open("list.txt", "w", encoding="utf-8") as f:
        for clip in clip_files:
            f.write(f"file '{clip}'\n")

    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0",
        "-i", "list.txt", "-c", "copy", "output.mp4"
    ], check=True)

    print("Final output.mp4 created successfully!")

if __name__ == "__main__":
    main()
