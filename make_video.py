import base64
import json
import math
import os
import shutil
import subprocess
import tempfile
import time
import requests

# ==========================================
# چینل برینڈنگ اور 100% Gemini سیٹنگز
# ==========================================
CHANNEL_NAME = "@eols"
GEMINI_IMAGE_MODEL = "gemini-2.5-flash-image"
GEMINI_TTS_MODEL = "gemini-3.8-flash-tts"
GEMINI_VOICE = "Puck"  # دیگر آوازیں: Charon, Kore, Fenrir, Aoede
AUDIO_SPEED = "1.08"   # 1.0 نارمل، 1.08 شارٹس کے لیے بہترین تیز رفتار
FPS = 30

# ==========================================
# ملٹی پل API Keys مینیجر (Auto-Rotation)
# ==========================================
API_KEYS = []
CURRENT_KEY_INDEX = 0


def load_api_keys():
    global API_KEYS
    raw_keys = os.environ.get("GEMINI_API_KEY", "")
    API_KEYS = [k.strip() for k in raw_keys.split(",") if k.strip()]
    if not API_KEYS:
        raise RuntimeError("GEMINI_API_KEY is missing in GitHub Secrets!")
    print(f"Loaded {len(API_KEYS)} Gemini API key(s) for rotation.")


def get_current_key():
    return API_KEYS[CURRENT_KEY_INDEX]


def rotate_key():
    global CURRENT_KEY_INDEX
    CURRENT_KEY_INDEX = (CURRENT_KEY_INDEX + 1) % len(API_KEYS)
    print(f"Switched to Gemini API Key #{CURRENT_KEY_INDEX + 1}")


def run_cmd(cmd):
    subprocess.run(cmd, check=True)


def find_asset(prefix, exts):
    for fname in os.listdir("."):
        low = fname.lower()
        if low.startswith(prefix) and any(low.endswith(ext) for ext in exts):
            return fname
    return None


def generate_image_gemini(prompt, output_path):
    clean_prompt = (
        f"Generate a vertical 9:16 portrait image: {prompt}. "
        f"Photorealistic, cinematic lighting, 8k ultra detailed, dramatic atmosphere, strictly no text or letters."
    )
    payload = {
        "contents": [{"parts": [{"text": clean_prompt}]}],
        "generationConfig": {"responseModalities": ["IMAGE"]},
    }

    total_keys = len(API_KEYS)
    for round_num in range(1, 3):  # زیادہ سے زیادہ 2 بار تمام Keys پر کوشش
        for _ in range(total_keys):
            api_key = get_current_key()
            key_num = CURRENT_KEY_INDEX + 1
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_IMAGE_MODEL}:generateContent?key={api_key}"

            try:
                r = requests.post(url, json=payload, timeout=90)
                if r.status_code == 200:
                    parts = r.json()["candidates"][0]["content"]["parts"]
                    for part in parts:
                        if "inlineData" in part:
                            with open(output_path, "wb") as f:
                                f.write(base64.b64decode(part["inlineData"]["data"]))
                            print(f"Gemini Image generated using Key #{key_num}.")
                            time.sleep(3)
                            return
                print(f"Image Key #{key_num} failed ({r.status_code}): {r.text[:160]}")
                if r.status_code in (429, 403, 400):
                    rotate_key()
                    time.sleep(2)
                    continue
            except Exception as e:
                print(f"Image Key #{key_num} error: {e}")
                rotate_key()
                time.sleep(3)

        if round_num == 1:
            print("All keys hit limit for image. Waiting 15s before retry round...")
            time.sleep(15)

    raise RuntimeError(f"All {total_keys} Gemini API keys failed for image prompt: {prompt}")


def generate_audio_gemini(text, output_path, work_dir):
    tts_instruction = (
        "You are a professional Pakistani Urdu documentary narrator. "
        "Maintain the exact same deep, calm, engaging tone and accent throughout. "
        "Read ONLY the exact text below verbatim without adding, skipping, or changing a single word:\n\n"
        f"{text}"
    )

    payload = {
        "contents": [{"parts": [{"text": tts_instruction}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {"voiceName": GEMINI_VOICE}
                }
            },
        },
    }

    total_keys = len(API_KEYS)
    for round_num in range(1, 3):  # زیادہ سے زیادہ 2 بار تمام Keys پر کوشش
        for _ in range(total_keys):
            api_key = get_current_key()
            key_num = CURRENT_KEY_INDEX + 1
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_TTS_MODEL}:generateContent?key={api_key}"

            try:
                r = requests.post(url, json=payload, timeout=90)
                if r.status_code == 200:
                    part = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]
                    audio_bytes = base64.b64decode(part["data"])
                    mime = part.get("mimeType", "audio/L16").lower()

                    raw_file = os.path.join(work_dir, f"raw_{os.path.basename(output_path)}")
                    with open(raw_file, "wb") as f:
                        f.write(audio_bytes)

                    if "l16" in mime or "pcm" in mime:
                        run_cmd([
                            "ffmpeg", "-y", "-f", "s16le", "-ar", "24000", "-ac", "1",
                            "-i", raw_file, "-af", f"atempo={AUDIO_SPEED},loudnorm", output_path
                        ])
                    else:
                        run_cmd([
                            "ffmpeg", "-y", "-i", raw_file, "-af", f"atempo={AUDIO_SPEED},loudnorm", output_path
                        ])

                    print(f"Gemini TTS generated using Key #{key_num}.")
                    time.sleep(3)
                    return

                print(f"TTS Key #{key_num} failed ({r.status_code}): {r.text[:160]}")
                if r.status_code in (429, 403, 400):
                    rotate_key()
                    time.sleep(2)
                    continue
            except Exception as e:
                print(f"TTS Key #{key_num} error: {e}")
                rotate_key()
                time.sleep(3)

        if round_num == 1:
            print("All keys hit limit for TTS. Waiting 15s before retry round...")
            time.sleep(15)

    raise RuntimeError(f"All {total_keys} Gemini API keys failed for TTS text: {text}")


def get_duration(media_path):
    res = subprocess.run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", media_path
    ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
    return float(res.stdout.strip())


def create_srt(text, duration, srt_path):
    words = text.split()
    chunks = [" ".join(words[i:i + 4]) for i in range(0, len(words), 4)] or [text]
    chunk_dur = duration / len(chunks)

    def fmt(sec):
        return f"{int(sec // 3600):02}:{int((sec % 3600) // 60):02}:{int(sec % 60):02},{int((sec % 1) * 1000):03}"

    with open(srt_path, "w", encoding="utf-8") as f:
        for idx, chunk in enumerate(chunks):
            f.write(f"{idx + 1}\n{fmt(idx * chunk_dur)} --> {fmt((idx + 1) * chunk_dur)}\n{chunk}\n\n")


def create_whoosh(work_dir):
    whoosh_path = os.path.join(work_dir, "whoosh.mp3")
    run_cmd([
        "ffmpeg", "-y", "-f", "lavfi", "-i", "anoisesrc=d=0.40:c=pink:a=0.22",
        "-af", "lowpass=f=1000,afade=t=in:st=0:d=0.20,afade=t=out:st=0.20:d=0.20",
        whoosh_path
    ])
    return whoosh_path


def get_motion_filter(scene_idx, total_frames):
    mode = scene_idx % 4
    if mode == 0:    # Smooth Zoom-In
        z, x, y = f"1+0.20*on/{total_frames}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    elif mode == 1:  # Smooth Zoom-Out
        z, x, y = f"1.20-0.20*on/{total_frames}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    elif mode == 2:  # Smooth Pan Left -> Right
        z, x, y = "1.18", f"(iw-iw/zoom)*on/{total_frames}", "ih/2-(ih/zoom/2)"
    else:            # Smooth Pan Right -> Left
        z, x, y = "1.18", f"(iw-iw/zoom)*(1-on/{total_frames})", "ih/2-(ih/zoom/2)"

    return (
        f"scale=1620:2880:force_original_aspect_ratio=increase,crop=1620:2880,"
        f"zoompan=z='{z}':x='{x}':y='{y}':d={total_frames}:s=1080x1920:fps={FPS}"
    )


def main():
    load_api_keys()

    with open("scenes.json", "r", encoding="utf-8") as f:
        scenes = json.load(f).get("scenes", [])

    if not scenes:
        raise ValueError("scenes.json is empty!")

    with tempfile.TemporaryDirectory() as work_dir:
        whoosh_file = create_whoosh(work_dir)
        clip_files, clip_durations = [], []

        subtitle_style = (
            "FontName=Noto Sans Arabic,FontSize=21,Bold=1,PrimaryColour=&H0000FFFF,"
            "OutlineColour=&H00000000,BackColour=&H80000000,BorderStyle=1,Outline=2.5,Shadow=1,"
            "Alignment=2,MarginV=65"
        )

        for i, scene in enumerate(scenes):
            print(f"--- Processing Scene {i + 1}/{len(scenes)} ---")
            img_path = os.path.join(work_dir, f"scene_{i}.jpg")
            audio_path = os.path.join(work_dir, f"scene_{i}.mp3")
            mixed_audio = os.path.join(work_dir, f"mixed_{i}.mp3")
            srt_path = os.path.join(work_dir, f"scene_{i}.srt")
            clip_path = os.path.join(work_dir, f"scene_{i}.mp4")

            # 100% صرف Gemini (آٹو Key Rotation کے ساتھ)
            generate_image_gemini(scene["imagePrompt"], img_path)
            generate_audio_gemini(scene["narration"], audio_path, work_dir)

            speech_dur = get_duration(audio_path)
            duration = speech_dur + 0.35
            total_frames = int(math.ceil(duration * FPS))
            create_srt(scene["narration"], speech_dur, srt_path)

            if i > 0:
                run_cmd([
                    "ffmpeg", "-y", "-i", audio_path, "-i", whoosh_file,
                    "-filter_complex", "[0:a]apad=pad_dur=0.35[a0];[a0][1:a]amix=inputs=2:duration=first:dropout_transition=0[out]",
                    "-map", "[out]", "-ar", "44100", "-ac", "2", mixed_audio
                ])
            else:
                run_cmd([
                    "ffmpeg", "-y", "-i", audio_path,
                    "-af", "apad=pad_dur=0.35", "-ar", "44100", "-ac", "2", mixed_audio
                ])

            escaped_srt = srt_path.replace("\\", "/").replace(":", "\\:")
            vf_filter = (
                f"{get_motion_filter(i, total_frames)},"
                f"eq=contrast=1.08:saturation=1.18,"
                f"vignette=PI/4,"
                f"drawtext=text='{CHANNEL_NAME}':fontsize=38:fontcolor=white@0.80:x=(w-text_w)/2:y=110:shadowcolor=black@0.8:shadowx=2:shadowy=2,"
                f"subtitles='{escaped_srt}':force_style='{subtitle_style}'"
            )

            run_cmd([
                "ffmpeg", "-y", "-loop", "1", "-i", img_path, "-i", mixed_audio,
                "-vf", vf_filter, "-c:v", "libx264", "-preset", "fast", "-crf", "22",
                "-c:a", "aac", "-b:a", "192k", "-pix_fmt", "yuv420p",
                "-t", str(duration), clip_path
            ])

            clip_files.append(clip_path)
            clip_durations.append(duration)

        # Smooth xfade Transitions
        merged_path = os.path.join(work_dir, "merged.mp4")
        trans_dur = 0.35
        transitions = ["slideleft", "fadeblack", "wipeup", "smoothright", "circleopen"]

        if len(clip_files) > 1:
            inputs = []
            for c in clip_files:
                inputs.extend(["-i", c])

            filters, v_curr, a_curr = [], "[0:v]", "[0:a]"
            offset = clip_durations[0] - trans_dur

            for idx in range(1, len(clip_files)):
                t_name = transitions[(idx - 1) % len(transitions)]
                v_next, a_next = f"[v{idx}]", f"[a{idx}]"
                filters.append(f"{v_curr}[{idx}:v]xfade=transition={t_name}:duration={trans_dur}:offset={offset:.2f}{v_next}")
                filters.append(f"{a_curr}[{idx}:a]acrossfade=d={trans_dur}{a_next}")
                v_curr, a_curr = v_next, a_next
                offset += clip_durations[idx] - trans_dur

            run_cmd([
                "ffmpeg", "-y", *inputs, "-filter_complex", ";".join(filters),
                "-map", v_curr, "-map", a_curr,
                "-c:v", "libx264", "-preset", "fast", "-crf", "22", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", merged_path
            ])
        else:
            shutil.copy(clip_files[0], merged_path)

        # Final Polish: Progress Bar + Logo + BGM (Single Pass)
        total_dur = get_duration(merged_path)
        bgm_file = find_asset("bgm", [".mp3", ".wav", ".m4a"])
        logo_file = find_asset("logo", [".png", ".jpg", ".jpeg", ".webp"])

        final_inputs = ["-i", merged_path]
        fc_parts = [f"[0:v]drawbox=x=0:y=ih-12:w='iw*t/{total_dur:.2f}':h=12:color=yellow@0.9:t=fill[vbar]"]
        v_out = "[vbar]"

        input_idx = 1
        if logo_file:
            print(f"Adding logo: {logo_file}")
            final_inputs.extend(["-i", logo_file])
            fc_parts.append(f"[{input_idx}:v]scale=150:-1[lg];{v_out}[lg]overlay=W-w-40:40[vfinal]")
            v_out = "[vfinal]"
            input_idx += 1

        if bgm_file:
            print(f"Adding BGM: {bgm_file}")
            final_inputs.extend(["-stream_loop", "-1", "-i", bgm_file])
            fc_parts.append(f"[{input_idx}:a]volume=0.16[bg];[0:a][bg]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[afinal]")
            a_out = "[afinal]"
        else:
            a_out = "0:a"

        run_cmd([
            "ffmpeg", "-y", *final_inputs,
            "-filter_complex", ";".join(fc_parts),
            "-map", v_out, "-map", a_out,
            "-c:v", "libx264", "-preset", "fast", "-crf", "21", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k",
            "output.mp4"
        ])

        print("100% Gemini Multi-Key Pro output.mp4 created successfully!")


if __name__ == "__main__":
    main()
