"""Runs the voice model in its own process, so a crash in it cannot close the app.

Started by engine.py. Reads one JSON request per line and answers with one JSON line.
"""
import faulthandler
import json
import os
import sys
from pathlib import Path


def load(folder, mode):
    # The library's multi-threaded loading crashes Apple's graphics code, so load in one thread.
    os.environ["HF_DEACTIVATE_ASYNC_LOAD"] = "1"
    os.environ["PYTORCH_ENABLE_MPS_FALLBACK"] = "1"
    os.environ["HF_HUB_OFFLINE"] = "1"
    import torch
    if mode == "cuda" and not torch.cuda.is_available():
        sys.exit("This copy of the voice engine cannot use the graphics card.")
    from omnivoice.models.omnivoice import OmniVoice
    from voicetut_tts import VoiceTutTTS
    from voicetut_tts.speakers import SpeakerRegistry

    # Convert on the processor first; only finished tensors are moved to the graphics chip.
    dtype = torch.float16 if mode in ("mps", "cuda") else torch.float32
    model = OmniVoice.from_pretrained(str(folder), dtype=dtype)
    if mode != "cpu":
        decoder = model.audio_tokenizer
        model.audio_tokenizer = None
        model.to(mode)
        model.audio_tokenizer = decoder  # the sound decoder does not support Apple graphics
    return VoiceTutTTS(model, registry=SpeakerRegistry(str(Path(folder) / "reference_speakers" / "references.json")))


def main(folder, mode):
    faulthandler.enable()
    # Libraries print to stdout, so keep a private copy for answers and send the rest to the log.
    answers = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)

    def answer(**data):
        answers.write(json.dumps(data) + "\n")
        answers.flush()

    import numpy as np

    tts = load(folder, mode)
    prompts = {}

    def speak(text, voice, steps, sample):
        """The voice sample is analysed once and kept; doing it for every sentence took most of the time."""
        if voice not in prompts:
            import torch
            from omnivoice.models.omnivoice import VoiceClonePrompt
            saved = Path(sample["prompt"]) if sample else Path(folder).parent / "voice-prompts" / f"{voice}.pt"
            try:
                prompts[voice] = VoiceClonePrompt(**torch.load(saved, map_location="cpu", weights_only=True))
            except Exception:
                audio, words = (sample["audio"], sample["text"]) if sample else tts._resolve_voice(voice, None, None, None)[:2]
                made = tts.model.create_voice_clone_prompt(ref_audio=audio, ref_text=words)
                prompts[voice] = made
                saved.parent.mkdir(parents=True, exist_ok=True)
                partial = saved.with_suffix(".partial")
                torch.save({"ref_audio_tokens": made.ref_audio_tokens.cpu(), "ref_text": made.ref_text,
                            "ref_rms": made.ref_rms}, partial)
                partial.replace(saved)
        return tts.model.generate(
            text=tts.normalizer.normalize(text), language=tts.language, voice_clone_prompt=prompts[voice],
            **tts._merge_params(None, {"num_step": steps}).as_kwargs())[0]

    answer(ready=True, rate=int(tts.sampling_rate))
    for request in sys.stdin:
        job = json.loads(request)
        try:
            audio = np.asarray(speak(job["text"], job["voice"], job.get("steps", 32), job.get("sample")), dtype=np.float32).reshape(-1)
            np.save(job["out"], audio)
            answer(ok=True)
        except Exception as error:
            import traceback
            traceback.print_exc()
            answer(ok=False, error=repr(error))


if __name__ == "__main__":
    main(*sys.argv[1:3])
