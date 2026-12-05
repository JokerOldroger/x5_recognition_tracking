"""Optional Qwen text dialogue for the zoo guide."""
import json
import os
import subprocess
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import URLError
from .knowledge import retrieve, UNAVAILABLE


class QwenDialogue:
    def __init__(self, root, config_path):
        config_path = Path(config_path)
        config = json.loads(config_path.read_text(encoding="utf-8"))
        self.root = root
        self.key = os.environ.get(config["api_key_env"], "").strip()
        key_path = Path(config["key_file"]).expanduser()
        if not self.key and key_path.is_file():
            if os.name == "posix" and key_path.stat().st_mode & 0o077:
                raise ValueError("Qwen key file requires chmod 600")
            self.key = key_path.read_text(encoding="utf-8").strip()
        self.url = config["base_url"].rstrip("/") + "/chat/completions"
        if not self.url.startswith("https://"):
            raise ValueError("Qwen endpoint must use HTTPS")
        self.model = config["model"]
        self.timeout = float(config.get("timeout_seconds", 15))
        self.prompt = (config_path.parent / config["prompt_file"]).read_text(encoding="utf-8")
        self.history = []
        self.tts = config.get("tts")

    def answer(self, subject, question, *, diagnostic=None):
        if not self.key:
            return "请先配置 Qwen API Key。", ""
        try:
            passages = retrieve(self.root, subject, question) if subject else []
            content = json.dumps({"subject": subject, "question": question[:500],
                                  "reference_passages": passages}, ensure_ascii=False)
            user = {"role": "user", "content": content}
            payload = {"model": self.model, "enable_thinking": False,
                       "max_tokens": 400, "temperature": 0.5,
                       "messages": [{"role": "system", "content": self.prompt}] + self.history + [user]}
            request = Request(self.url, data=json.dumps(payload).encode(), headers={
                "Authorization": "Bearer " + self.key, "Content-Type": "application/json"})
            with urlopen(request, timeout=self.timeout) as response:
                choice = json.loads(response.read(64000))["choices"][0]
            answer = choice["message"]["content"]
            if choice.get("finish_reason") != "stop" or not isinstance(answer, str) or not answer.strip():
                raise ValueError("Invalid or incomplete answer")
            self.history = (self.history + [user, {"role": "assistant", "content": answer}])[-12:]
            return answer.strip(), "Qwen 生成 · 请核实科普内容"
        except (URLError, OSError, ValueError, KeyError, IndexError, TypeError):
            if diagnostic:
                diagnostic("Qwen request failed; check key, endpoint, model and network.")
            return UNAVAILABLE, ""

    def speak(self, text, device):
        payload = {"model": self.tts["model"], "input": {
            "text": text, "voice": self.tts["voice"], "language_type": "Chinese"}}
        request = Request(self.tts["url"], data=json.dumps(payload).encode(), headers={
            "Authorization": "Bearer " + self.key, "Content-Type": "application/json"})
        with urlopen(request, timeout=self.timeout) as response:
            audio_url = json.load(response)["output"]["audio"]["url"]
        if not isinstance(audio_url, str) or not audio_url.startswith("https://"):
            raise ValueError("Missing HTTPS audio URL")
        with urlopen(audio_url, timeout=self.timeout) as response:
            wav = response.read(8000001)
        if len(wav) > 8000000 or wav[:4] != b"RIFF" or wav[8:12] != b"WAVE":
            raise ValueError("Invalid WAV response")
        subprocess.run(["aplay", "-q", "-D", device], input=wav, check=True, timeout=90)

    def spoken_answer(self, subject, question, device):
        first = not self.history
        text, source = self.answer(subject, question)
        if source and first and not text.startswith("哈喽呀"):
            text = "哈喽呀！" + text
            self.history[-1]["content"] = text
        if source and self.tts:
            try:
                self.speak(text, device)
            except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
                source += " · 扬声器播报失败"
        return text, source
