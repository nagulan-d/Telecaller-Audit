from backend.transcript import assign_diarized_speakers


def test_assigns_transcript_segments_to_the_speaker_with_most_overlap():
    transcript = [
        {"segment_id": "word_1", "start": 0.2, "end": 0.7, "speaker_id": "UNKNOWN", "text": "Hello"},
        {"segment_id": "word_2", "start": 1.2, "end": 1.6, "speaker_id": "UNKNOWN", "text": "Hi"},
    ]
    diarization = [
        {"start": 0.0, "end": 1.0, "speaker": "SPEAKER_00"},
        {"start": 1.0, "end": 2.0, "speaker": "SPEAKER_01"},
    ]

    result = assign_diarized_speakers(transcript, diarization)

    assert [segment["speaker_id"] for segment in result] == ["SPEAKER_00", "SPEAKER_01"]
    assert transcript[0]["speaker_id"] == "UNKNOWN"


def test_keeps_unknown_speaker_when_transcript_has_no_usable_timing_or_overlap():
    transcript = [
        {"start": 0.0, "end": 0.0, "speaker_id": "UNKNOWN", "text": "untimed"},
        {"start": 3.0, "end": 3.5, "speaker_id": "UNKNOWN", "text": "silence"},
        {"speaker_id": "UNKNOWN", "text": "missing timing"},
    ]
    diarization = [{"start": 0.0, "end": 2.0, "speaker": "SPEAKER_00"}]

    result = assign_diarized_speakers(transcript, diarization)

    assert [segment["speaker_id"] for segment in result] == ["UNKNOWN"] * 3
