import json
import os
import subprocess
import time
import urllib.parse
import requests
from gtts import gTTS

def download_image(prompt, output_path):
    encoded = urllib.parse.quote(f"{prompt}, vertical 9:16, cinematic lighting, 8k, ultra realistic")
    url = f"https://image.pollinations.ai/prompt/{encoded}?width=1080&height=1920&nologo=true"
    for attempt in range(3):
        try:
            r = requests.get(url, timeout=60)
            if r.status_code == 200 and len(r.content) > 5000:
                with open(output_path, "wb") as f:
                    f.write(r.content)
                return True
        except Exception as e:
            print(f"Image retry {attempt+1}: {e}")
            time.sleep(2)
    raise Exception(f"Failed to download image for prompt: {prompt}")

def generate_audio(text, voice, output_path):
    # پہلے 2 بار edge-tts سے کوشش کریں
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

    # اگر edge-tts بلاک کرے تو خودکار Google TTS بیک اپ استعمال کریں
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

    for i, scene in enumerate(scenes):
        img_path = f"scene_{i}.jpg"
        audio_path = f"scene_{i}.mp3"
        clip_path = f"scene_{i}.mp4"

        print(f"Processing Scene {i+1}...")
        download_image(scene["imagePrompt"], img_path)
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
