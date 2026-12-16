"""Make one Kokoro-82M WAV per narrated segment of a spec file.

  stills/.venv/bin/python narrate.py SPEC.py AUDIO_DIR
Writes AUDIO_DIR/<id>-<hash>.wav (24 kHz mono) and AUDIO_DIR/durations.json.
Segment ids are "%03d" of the index in SEGS; segments with no "say" are skipped.
Wavs are cached by text hash, so re-running only speaks changed lines.
The spec may set VOICE (default af_heart) and SPEED (default 1.05).
Model files live in $KOKORO_DIR (default ~/.cache/kokoro); setup.sh downloads them.
"""
import sys, os, json, hashlib, wave, importlib.util
import numpy as np
from kokoro_onnx import Kokoro

KDIR = os.environ.get("KOKORO_DIR", os.path.expanduser("~/.cache/kokoro"))
MODEL, VOICES = os.path.join(KDIR, "kokoro-v1.0.onnx"), os.path.join(KDIR, "voices-v1.0.bin")


def load_spec(path):
    s = importlib.util.spec_from_file_location("spec", path)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def main(spec_path, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    spec = load_spec(spec_path)
    voice, speed = getattr(spec, "VOICE", "af_heart"), getattr(spec, "SPEED", 1.05)
    k = Kokoro(MODEL, VOICES)
    durs = {}
    for i, seg in enumerate(spec.SEGS):
        text = seg.get("say")
        if not text:
            continue
        sid = "%03d" % i
        h = hashlib.sha1(f"{voice}|{speed}|{text}".encode()).hexdigest()[:10]
        path = os.path.join(out_dir, f"{sid}-{h}.wav")
        if not os.path.exists(path):
            for old in os.listdir(out_dir):
                if old.startswith(sid + "-"):
                    os.remove(os.path.join(out_dir, old))
            samples, sr = k.create(text, voice=voice, speed=speed, lang="en-us")
            pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2")
            with wave.open(path, "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(pcm.tobytes())
        with wave.open(path) as w:
            durs[sid] = {"file": os.path.basename(path), "dur": w.getnframes() / w.getframerate()}
    json.dump(durs, open(os.path.join(out_dir, "durations.json"), "w"), indent=1)
    print("narrated", len(durs), "segments, total %.1f s" % sum(d["dur"] for d in durs.values()))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
