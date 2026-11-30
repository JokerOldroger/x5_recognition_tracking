"""Offline Mandarin speech through an ALSA playback device."""
import argparse
import os
import subprocess
from threading import Lock, Thread


TEST_PHRASE = "语音播报测试。"


def speak(phrase, device, recording=None):
    if recording is not None:
        subprocess.run(
            ["aplay", "-q", "-D", device, str(recording)],
            stderr=subprocess.PIPE, check=True, timeout=20,
        )
        return
    wave = subprocess.run(
        ["espeak-ng", "-v", "cmn", "-s", "150", "--stdout", phrase],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, timeout=5,
    ).stdout
    subprocess.run(
        ["aplay", "-q", "-D", device], input=wave,
        stderr=subprocess.PIPE, check=True, timeout=8,
    )


class Commentary:
    def __init__(self, device, warn):
        self.device = device
        self.warn = warn
        self.busy = Lock()
        self.failed = False

    def announce(self, phrase, recording=None):
        if self.failed:
            return True
        if not self.busy.acquire(blocking=False):
            return False
        try:
            Thread(target=self._play, args=(phrase, recording), daemon=True).start()
        except RuntimeError as exc:
            self.failed = True
            self.busy.release()
            self.warn(f"Voice commentary disabled: {exc}")
        return True

    def _play(self, phrase, recording):
        try:
            speak(phrase, self.device, recording)
        except (OSError, subprocess.SubprocessError) as exc:
            self.failed = True
            self.warn(f"Voice commentary disabled: {describe_error(exc)}")
        finally:
            self.busy.release()


def describe_error(exc):
    if isinstance(exc, subprocess.CalledProcessError) and exc.stderr:
        return exc.stderr.decode(errors="replace").strip() or str(exc)
    return str(exc)


def main():
    parser = argparse.ArgumentParser(description="Test offline Mandarin playback.")
    parser.add_argument("--device", default=os.environ.get("DINGDONG_AUDIO_DEVICE", "default"))
    args = parser.parse_args()
    try:
        speak(TEST_PHRASE, args.device)
    except (OSError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"Audio test failed: {describe_error(exc)}\n")


if __name__ == "__main__":
    main()
