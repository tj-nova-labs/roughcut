# Security policy

roughcut reads the shot list and media files you give it, runs your local `ffmpeg` / `ffprobe`, and writes
outputs where you tell it. It makes no network requests. The optional extras download model weights on first
use (Silero VAD ships its weights in the package; faster-whisper fetches the Whisper model you name).

Report vulnerabilities privately: GitHub *Security* tab, then *Report a vulnerability*. Please do not open
public issues for security reports. We aim to reply within 7 days.
