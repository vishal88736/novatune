"""
Free, local speech-emotion recognition.

Voice tone carries information the transcript loses — flat affect, agitation,
warmth. `superb/wav2vec2-base-superb-er` is a small (≈360 MB), freely
licensed audio-classification model that predicts four broad emotions. We map
those onto the same GoEmotions vocabulary the rest of the stack already uses,
so voice and text signals can be blended into one mood vector.

Audio is decoded locally with ffmpeg to 16 kHz mono PCM; no audio leaves the
machine for this step. The model is loaded lazily on first use and cached for
the process lifetime.
"""

import io
import subprocess
import wave
from functools import lru_cache
from typing import Any

import numpy as np
from numpy.typing import NDArray
from transformers import pipeline

from service.config import settings

SAMPLE_RATE = 16_000
FFMPEG_TIMEOUT_SECONDS = 30

# Model labels -> GoEmotions labels. The Superb ER model ships `neu`, `hap`,
# `ang`, `sad`; the rest are here so a richer checkpoint can be swapped in
# through config without touching callers.
SPEECH_TO_GOEMOTIONS: dict[str, str] = {
    "neu": "neutral",
    "neutral": "neutral",
    "hap": "joy",
    "happy": "joy",
    "happiness": "joy",
    "sad": "sadness",
    "sadness": "sadness",
    "ang": "anger",
    "anger": "anger",
    "angry": "anger",
    "fea": "fear",
    "fear": "fear",
    "fearful": "fear",
    "dis": "disgust",
    "disgust": "disgust",
    "sur": "surprise",
    "surprise": "surprise",
    "surprised": "surprise",
}


def decode_audio(audio_bytes: bytes) -> NDArray[np.float32]:
    """
    Decodes any ffmpeg-supported container (webm/opus, ogg, mp4, wav, …)
    into mono float32 samples at 16 kHz.
    """
    if not audio_bytes:
        raise ValueError("Cannot decode an empty recording.")

    process = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            "pipe:0",
            "-f",
            "wav",
            "-ac",
            "1",
            "-ar",
            str(SAMPLE_RATE),
            "pipe:1",
        ],
        input=audio_bytes,
        capture_output=True,
        timeout=FFMPEG_TIMEOUT_SECONDS,
        check=False,
    )
    if process.returncode != 0 or not process.stdout:
        raise ValueError("ffmpeg could not decode the recording.")

    with wave.open(io.BytesIO(process.stdout), "rb") as wav:
        frames = wav.readframes(wav.getnframes())

    samples = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    if samples.size == 0:
        raise ValueError("The decoded recording was empty.")
    return samples


@lru_cache(maxsize=1)
def _classifier() -> Any:
    return pipeline(
        "audio-classification",
        model=settings.speech_emotion_model_name,
        device=-1,  # CPU: keeps the service runnable on a small box
    )


class SpeechEmotionProvider:
    def classify(self, audio_bytes: bytes) -> dict[str, float]:
        samples = decode_audio(audio_bytes)
        predictions = _classifier()(samples, sampling_rate=SAMPLE_RATE, top_k=None)
        scores: dict[str, float] = {}
        for item in predictions:
            label = SPEECH_TO_GOEMOTIONS.get(str(item["label"]).lower(), str(item["label"]).lower())
            scores[label] = round(float(item["score"]), 4)
        return scores


speech_emotion_provider = SpeechEmotionProvider()
