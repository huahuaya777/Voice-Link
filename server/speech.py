"""Extensible PVE speech recognition contract; disabled in VoiceLink 1.0.

No microphone access, audio storage, model downloads or inference in this release.
A later provider can run locally or call a separate trusted ASR service.
"""
from dataclasses import dataclass
from typing import Protocol

@dataclass(frozen=True)
class Transcription:
    text: str
    language: str | None = None
    provider: str | None = None

class SpeechRecognizer(Protocol):
    name: str
    def transcribe(self, audio: bytes, media_type: str, language: str | None = None) -> Transcription:
        """Return recognized text only; never send to an agent or execute commands."""
        ...

class SpeechService:
    def __init__(self, provider: SpeechRecognizer | None = None):
        self.provider=provider
    def capabilities(self):
        return {"enabled":self.provider is not None,"providers":[self.provider.name] if self.provider else [],
                "future_endpoint":"/api/v1/asr/transcribe"}
    def transcribe(self,audio:bytes,media_type:str,language:str|None=None)->Transcription:
        if self.provider is None: raise NotImplementedError("No speech recognition provider configured")
        return self.provider.transcribe(audio,media_type,language)
