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
# اپنے چینل کی برینڈنگ یہاں سیٹ کریں
# ==========================================
CHANNEL_NAME = "@eols"  # یہاں اپنے چینل کا نام یا ہینڈل لکھیں
VOICE_SPEED = "+18%"            # آواز کی رفتار (+15% سے +22% شارٹس کے لیے بہترین ہے)

def download_image(prompt, output_path, fallback_path=None):
    short_prompt = prompt[:150]
    encoded = urllib.parse.quote(f"{short_prompt}, vertical 9:16, cinematic lighting, 8k, ultra detailed, dramatic")
    url = f"https://image.pollinations.ai/prompt/{encoded}?width=1080&height=1920&nologo=true"
    headers = {"User-Agent": "Mozilla/5.0"}

    for attempt in range(3):
        try:
            r = requests.get(url, headers=headers, timeout=60)
            if r.status_code == 200 and len(r.content) > 5000:
                with open(output_path, "wb") as f:
                    f.write(r.content)
                time.sleep(2)
                return True
        except Exception as e:
            print(f"Image retry {attempt+1}: {e}")
            time.sleep(3)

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
    # 1. نیچرل اور تیز آواز کے لیے edge-tts (3 بار کوشش)
    for attempt in range(3):
        try:
            subprocess.run([
                "edge-tts",
                "--voice", voice,
                "--rate", VOICE_SPEED,
                "--text", text,
                "--write-media", output_path
            ], check=True)
            if os.path.exists(output_path) and os.path.getsize(output_path) > 1000:
                print("Natural edge-tts audio generated!")
                return
        except Exception as e:
            print(f"edge-tts attempt {attempt+1} failed: {e}")
            time.sleep(3)

    # 2. بیک اپ gTTS (اسے بھی FFmpeg سے 1.22x تیز کر دیں گے تاکہ بورنگ نہ لگے)
    print("Switching to fast gTTS backup...")
    raw_path = "raw_" + output_path
    lang = "ur" if voice.lower().startswith("ur") else "en"
    tts = gTTS(text=text, lang=lang)
    tts.save(raw_path)
    subprocess.run([
        "ffmpeg", "-y", "-i", raw_path,
        "-filter:a", "atempo=1.22",
        output_path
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
    chunk_size = 4  # 4 الفاظ کے تیز اور بڑے شارٹس اسٹائل کیپشنز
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
    # اگر ریپو میں whoosh.mp3 نہیں ہے تو FFmpeg سے خودکار ساؤنڈ ایفیکٹ بنائیں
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

        duration = get_audio_duration(audio_path) + 0.35  # ٹرانزیشن کے لیے 0.35s اضافی وقفہ
        total_frames = int(math.ceil(duration * 30))
        create_srt(scene["narration"], duration - 0.35, srt_path)

        # ہر سین کے شروع میں ہلکا سا Whoosh ساؤنڈ ایفیکٹ شامل کریں (سین 1 کے علاوہ)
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

        # مختلف موشن اینیمیشنز (Zoom-In، Zoom-Out، Pan Left/Right)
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

        # کلر بوسٹ + موشن + ویگنیٹ + چینل برینڈنگ واٹر مارک + کیپشنز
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

    # تمام کلپس کو Smooth xfade ٹرانزیشنز کے ساتھ جوڑنا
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

    # اگر ریپو میں bgm.mp3 موجود ہو تو 12% والیوم پر بیک گراؤنڈ میوزک شامل کریں
    if os.path.exists("bgm.mp3"):
        print("Adding background music (bgm.mp3)...")
        subprocess.run([
            "ffmpeg", "-y", "-i", raw_output, "-stream_loop", "-1", "-i", "bgm.mp3",
            "-filter_complex", "[1:a]volume=0.12[bg];[0:a][bg]amix=inputs=2:duration=first:dropout_transition=2[aout]",
            "-map", "0:v", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "output.mp4"
        ], check=True)
    else:
        shutil.copy(raw_output, "output.mp4")

    # اگر ریپو میں logo.png موجود ہو تو اوپر دائیں کونے میں لوگو لگا دیں
    if os.path.exists("logo.png"):
        print("Adding channel logo (logo.png)...")
        shutil.move("output.mp4", "temp_no_logo.mp4")
        subprocess.run([
            "ffmpeg", "-y", "-i", "temp_no_logo.mp4", "-i", "logo.png",
            "-filter_complex", "[1:v]scale=140:-1[lg];[0:v][lg]overlay=W-w-40:40",
            "-c:a", "copy", "output.mp4"
        ], check=True)

    print("Pro v3 output.mp4 created successfully!")

if __name__ == "__main__":
    main()
