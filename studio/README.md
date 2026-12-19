# Studio
1. `studio/reels/KEY.json`: script, scenes, hooks, caption. Drawings are in `art.py`; a scene can use `"img": path` instead.
2. Preview without voice: `python studio/reel.py KEY --still` (stills) or without `--still` (silent draft), both in `work/`.
3. Voice: ElevenLabs `creative_generate_speech`, eleven_v4, clone "Mohad Darwish", **generations_count 1**; save as `studio/voice/KEY.mp3`. Use the spelling fixes from his notes for the voice text only; the script in the JSON is what shows on screen.
4. `python studio/reel.py KEY` writes `media/plan/KEY.mp4` (about 1 min). Word timing needs `pip install sherpa-onnx` and the model named in reel.py unpacked to /home/claude/asr/m.
5. `python studio/plan_add.py KEY`, then commit and push: the planner publishes 3 trials and the winner.
Carousels: edit `carousels.json`, run `python studio/carousel.py KEY`.
