
import os
import sys
import json
import torch
import soundfile as sf
from pathlib import Path
from pyannote.audio import Pipeline
from pyannote.audio.pipelines import SpeakerDiarization
from pyannote.audio.pipelines.speaker_diarization import DiarizeOutput
from pyannote.core import Annotation

MODEL_ID = "pyannote/speaker-diarization-community-1"

BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = BASE_DIR / "output"


def main():
    if len(sys.argv) < 2:
        print("Usage: python scripts/diarize.py input/test_call.wav")
        return

    audio_path = Path(sys.argv[1]).resolve()

    if not audio_path.exists():
        print(f"Audio file not found: {audio_path}")
        return

    token = os.getenv("HF_TOKEN")

    if not token:
        print("HF_TOKEN is not configured.")
        return

    OUTPUT_DIR.mkdir(exist_ok=True)

    device = torch.device(
        "cuda" if torch.cuda.is_available() else "cpu"
    )

    print("Loading pyannote Community-1...")
    print("Device:", device)

    pipeline = Pipeline.from_pretrained(
        MODEL_ID,
        token=token
    )

    if pipeline is None:
        raise RuntimeError(f"Failed to load the pyannote pipeline: {MODEL_ID}")
    if not isinstance(pipeline, SpeakerDiarization):
        raise TypeError(f"Unexpected pipeline type: {type(pipeline).__name__}")

    pipeline.to(device)

    print("Loading audio...")

    # Read audio without TorchCodec
    audio, sample_rate = sf.read(
        str(audio_path),
        dtype="float32",
        always_2d=True
    )

    waveform = torch.from_numpy(audio.T.copy())

    print("Sample rate:", sample_rate)
    print("Audio shape:", waveform.shape)

    print("Starting speaker diarization...")

    result = pipeline.apply(
        {
            "waveform": waveform,
            "sample_rate": sample_rate
        },
        num_speakers=2
    )

    annotation = result.speaker_diarization if isinstance(result, DiarizeOutput) else result
    if not isinstance(annotation, Annotation):
        raise TypeError(f"Unexpected diarization output type: {type(annotation).__name__}")

    segments = []

    for turn, _, speaker in annotation.itertracks(
        yield_label=True
    ):
        segments.append({
            "start": round(turn.start, 3),
            "end": round(turn.end, 3),
            "duration": round(turn.end - turn.start, 3),
            "speaker": speaker
        })

    output_data = {
        "model": MODEL_ID,
        "audio_file": audio_path.name,
        "device": str(device),
        "number_of_speakers": len(
            set(s["speaker"] for s in segments)
        ),
        "segments": segments
    }

    json_path = OUTPUT_DIR / "diarization.json"
    rttm_path = OUTPUT_DIR / "diarization.rttm"

    with open(json_path, "w", encoding="utf-8") as file:
        json.dump(output_data, file, indent=4)

    with open(rttm_path, "w", encoding="utf-8") as file:
        annotation.write_rttm(file)

    print("\nDIARIZATION COMPLETED")
    print("JSON:", json_path)
    print("RTTM:", rttm_path)

    print("\nSPEAKER SEGMENTS:")

    for segment in segments:
        print(
            f"{segment['start']:7.2f}s - "
            f"{segment['end']:7.2f}s | "
            f"{segment['speaker']}"
        )


if __name__ == "__main__":
    main()
