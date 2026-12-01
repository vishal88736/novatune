"""Mood label -> concrete music search descriptor.

These phrases are deliberately specific: "sad music" returns generic
compilations, while "melancholic indie folk" returns actual songs. The
ai-engine keeps the same mapping for the voice path; this copy exists because
website/backend also generates queues for non-voice entry points (dashboard,
discovery, trending).
"""

MOOD_SEARCH_QUERIES: dict[str, str] = {
    "admiration": "uplifting indie anthems",
    "amusement": "playful feel good songs",
    "anger": "intense rock songs",
    "annoyance": "gritty garage rock",
    "approval": "warm acoustic favourites",
    "caring": "gentle soul songs",
    "confusion": "dreamy atmospheric indie",
    "curiosity": "eclectic indie discoveries",
    "desire": "slow burn r&b",
    "disappointment": "melancholic indie folk",
    "disapproval": "brooding alternative rock",
    "disgust": "raw punk songs",
    "embarrassment": "soft lo-fi songs",
    "excitement": "high energy dance anthems",
    "fear": "calming ambient music",
    "gratitude": "warm folk songs",
    "grief": "quiet acoustic songs about loss",
    "joy": "bright upbeat pop songs",
    "love": "romantic soul songs",
    "nervousness": "soothing ambient piano",
    "optimism": "hopeful indie pop",
    "pride": "confident hip hop",
    "realization": "thoughtful singer songwriter",
    "relief": "slow calming folk",
    "remorse": "sparse acoustic ballads",
    "sadness": "melancholic indie folk",
    "surprise": "eclectic left field pop",
    "neutral": "chill indie songs",
}


def search_query_for(label: str) -> str:
    normalized = label.strip().lower()
    return MOOD_SEARCH_QUERIES.get(normalized, f"{normalized} songs")


def arc_for(valence: float, arousal: float) -> str:
    """Chooses a listening arc from the mood projection."""
    if arousal <= -0.15:
        return "wind_down"
    if arousal >= 0.25:
        return "build"
    return "steady"
