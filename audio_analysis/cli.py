import argparse, json
from .config import Config
from .emotion import load_backend
from .inputs import CallInputs, load_inputs_json
from .pipeline import analyze_call


def main():
    p = argparse.ArgumentParser(description="Audio Emotion & Voice Analysis")
    p.add_argument("--call-id", required=True); p.add_argument("--audio", required=True)
    p.add_argument("--inputs", help="JSON from diarization/VAD/ASR (see inputs.py)")
    p.add_argument("--backend", default="none", choices=["none", "emotion2vec", "speechbrain"])
    p.add_argument("--out", default="result.json")
    a = p.parse_args()
    cfg = Config(emotion_backend=a.backend)
    res = analyze_call(a.call_id, a.audio, load_inputs_json(a.inputs) if a.inputs else CallInputs(), load_backend(cfg), cfg)
    json.dump(res, open(a.out, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    print(f"{res['status']} -> {a.out}")


if __name__ == "__main__":
    main()
