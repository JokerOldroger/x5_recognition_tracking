"""Voice-triggered animal guide with a loopback-only browser preview."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from html import escape
import json
import os
from pathlib import Path
from queue import Empty, SimpleQueue
import re
import subprocess
from threading import Event, Lock, Thread
import time

import cv2
import numpy as np

from .animal_guide import SUBJECTS, Classifier, display_label, recording_for
from .knowledge import DEFAULT_KEY, Knowledge, load_key
from .qwen_dialogue import QwenDialogue
from .lighting import LightState
from .speech import Commentary
from .tennis_tracking import create_tracker, detect_tennis_balls, draw_tracks, snapshot_track


QUESTIONS = ("什么动物", "什么小动物", "什么建筑", "这是什么塔", "这是什么呀", "叫什么", "介绍一下", "什么名字")
FOLLOW = ("跟着我", "跟我走", "继续跟球", "跟着球", "跟踪网球")
STOP = ("停下来", "停一下", "停止跟踪", "别跟了")
UNKNOWN = "我还没看清。请把动物图片放到镜头中间，再问我一次。"
PAGE = """<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>@TITLE@</title>
<style>
body{margin:0;background:#f4f6ef;color:#203329;font:18px system-ui,sans-serif}
main{max-width:760px;margin:auto;padding:24px} h1{margin:0 0 12px}
img{display:block;width:100%;aspect-ratio:4/3;object-fit:contain;background:#172820;border-radius:12px}
p{margin:12px 0} #status{font-weight:700} #answer{min-height:2em}
</style>
<main><h1>@TITLE@</h1><p>@PROMPT@</p>
<img alt="X5 摄像头实时画面"><p id="status">正在连接摄像头…</p><p id="answer"></p>
<p id="source"></p><button id="read" hidden>朗读资料回答</button></main>
<script>
const image=document.querySelector('img'), statusLine=document.querySelector('#status');
const answer=document.querySelector('#answer');
const sourceLine=document.querySelector('#source'), read=document.querySelector('#read');
read.onclick=()=>{
  const voice=new SpeechSynthesisUtterance(answer.textContent);
  voice.lang='zh-CN';
  voice.rate=0.9;
  speechSynthesis.cancel();
  speechSynthesis.speak(voice);
};
async function refresh(){
  try {
    const response=await fetch('/state',{cache:'no-store'});
    const {status, text, frame, source}=await response.json();
    statusLine.textContent=status; answer.textContent=text;
    sourceLine.textContent=source ? '资料来源 · '+source : '';
    read.hidden=!source || !('speechSynthesis' in window);
    if(frame) image.src='/frame?'+frame;
  } catch { statusLine.textContent='连接中断，正在重试…'; }
  setTimeout(refresh,250);
}
refresh();
</script></html>"""


def is_question(text):
    normalized = re.sub(r"[\s，。？！、]", "", text)
    return any(question in normalized for question in QUESTIONS)


def voice_command(text):
    normalized = re.sub(r"[\s，。？！、]", "", text)
    if any(command in normalized for command in STOP):
        return "stop"
    if is_question(normalized):
        return "animal"
    if any(command in normalized for command in FOLLOW):
        return "follow"
    if any(word in normalized for word in ("动物园", "小导游", "上海话", "哈喽", "逛逛", "白相")):
        return "knowledge"
    if re.search(r"什么|为什么|怎么|哪里|哪儿|多高|多大|多长|多久|多少|几米|几岁|几种|哪一年|吗$", normalized):
        return "knowledge"
    return None


class Preview:
    def __init__(self):
        self.lock = Lock()
        self.frame = b""
        self.number = 0
        self.state = ("等待提问", "")
        self.source = ""

    def set_state(self, status, text="", source=""):
        with self.lock:
            self.state = status, text
            self.source = source

    def update_frame(self, frame):
        ok, jpeg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 78])
        if ok:
            with self.lock:
                self.frame = jpeg.tobytes()
                self.number += 1

    def handler(self, title="图片科普", prompt="把图片放到方框里，问「这是什么动物呀？」或「这是什么建筑呀？」"):
        preview = self
        page = PAGE.replace("@TITLE@", escape(title)).replace("@PROMPT@", escape(prompt)).encode()

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                path = self.path.split("?", 1)[0]
                with preview.lock:
                    if path == "/":
                        content_type, body = "text/html; charset=utf-8", page
                    elif path == "/frame" and preview.frame:
                        content_type, body = "image/jpeg", preview.frame
                    elif path == "/state":
                        status, text = preview.state
                        content_type = "application/json"
                        body = json.dumps(dict(status=status, text=text, frame=preview.number, source=preview.source)).encode()
                    else:
                        self.send_error(404)
                        return
                self.send_response(200)
                self.send_header("Content-Type", content_type)
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                try:
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def log_message(self, *_args):
                pass

        return Handler


def listen(recorder, recognizer, commands, stopped, paused, zoo=False):
    while not stopped.is_set():
        samples = recorder.stdout.read(3200)
        if not samples:
            stopped.set()
            break
        if paused.is_set():
            recognizer.Reset()
            continue
        if recognizer.AcceptWaveform(samples):
            text = json.loads(recognizer.Result()).get("text", "")
            command = voice_command(text)
            if zoo and text.strip() and command is None:
                command = "knowledge"
            if command:
                commands.put((command, text))


class BallPreview:
    def __init__(self, model_zoo, fps):
        self.tracker = create_tracker(model_zoo, fps, 15, 0.8)
        self.lower = np.array([24, 75, 65], dtype=np.uint8)
        self.upper = np.array([85, 255, 255], dtype=np.uint8)
        self.track_id = None
        self.matches = 0

    def update(self, frame):
        detections = detect_tennis_balls(frame, self.lower, self.upper, 60, 0.60)
        tracks = [snapshot_track(track) for track in
                  self.tracker.update(detections, frame.shape[:2], frame.shape[:2])]
        draw_tracks(frame, tracks)
        if len(tracks) != 1:
            self.track_id, self.matches = None, 0
            return "未锁定单个网球 · 模拟轮速 0"
        track = tracks[0]
        track_id = track["track_id"]
        self.matches = self.matches + 1 if track_id == self.track_id else 1
        self.track_id = track_id
        x1, y1, x2, y2 = track["bbox_xyxy"]
        width = frame.shape[1]
        size = ((x2 - x1) + (y2 - y1)) / (2 * width)
        centered = abs(track["center_xy"][0] - width / 2) <= width * 0.15
        if self.matches < 4 or not centered or size >= 0.12:
            return f"轨迹 #{track_id} · 停车 · 模拟轮速 0"
        speed = round(60 * min(1, (0.12 - size) / 0.07))
        return f"轨迹 #{track_id} · 模拟前进 {speed} mm/s"


def show_result(frame, animal, confidence):
    height, width = frame.shape[:2]
    side = min(height, width)
    x, y = (width - side) // 2, (height - side) // 2
    cv2.rectangle(frame, (x, y), (x + side - 1, y + side - 1), (20, 220, 70), 2)
    label = display_label(animal, confidence)
    cv2.putText(frame, label, (12, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (20, 220, 70), 2)


def camera_session(args, preview, commands, stopped, paused, speaker, knowledge, executor, lights=None):
    classifier = Classifier(args.model_dir)
    camera = cv2.VideoCapture(args.camera, cv2.CAP_V4L2)
    candidate = animal = None
    confidence = deadline = next_check = next_preview = resume_at = 0.0
    matches = 0
    ball = None
    last_subject = None
    online_answer = None
    correct_until = 0.0
    try:
        if not camera.isOpened():
            raise RuntimeError(f"Cannot open camera {args.camera}")
        fps = camera.get(cv2.CAP_PROP_FPS)
        if not np.isfinite(fps) or fps <= 0:
            fps = 30.0
        while not stopped.is_set():
            ok, frame = camera.read()
            if not ok:
                raise RuntimeError(f"Cannot read camera {args.camera}")
            now = time.monotonic()
            try:
                command, question = commands.get_nowait()
            except Empty:
                command, question = None, ""
            if command == "stop":
                ball, deadline = None, 0.0
                correct_until = 0.0
                preview.set_state("已停止跟球 · 模拟轮速 0")
            elif command == "animal" and not paused.is_set():
                ball = None
                last_subject = None
                correct_until = 0.0
                paused.set()
                deadline, next_check = now + 4.5, now
                candidate, matches = None, 0
                preview.set_state("已停止跟球 · 模拟轮速 0 · 正在识图…")
            elif command == "knowledge" and not paused.is_set() and ball is None:
                if last_subject is None and not isinstance(knowledge, QwenDialogue):
                    preview.set_state("请先问这是什么动物或建筑")
                elif not knowledge.key:
                    preview.set_state("在线问答未配置 · 模拟轮速 0")
                else:
                    paused.set()
                    preview.set_state("正在查找科普资料…")
                    if isinstance(knowledge, QwenDialogue):
                        online_answer = executor.submit(knowledge.spoken_answer, last_subject, question, args.audio_device)
                    else:
                        online_answer = executor.submit(knowledge.answer, last_subject, question)
            elif command == "follow" and not paused.is_set():
                if args.model_zoo is None:
                    preview.set_state("当前未启用网球调试")
                else:
                    last_subject = None
                    correct_until = 0.0
                    ball = BallPreview(args.model_zoo, fps)
            if ball is not None:
                if lights is not None:
                    lights.publish("tracking", now)
                status = ball.update(frame)
                if now >= next_preview:
                    preview.set_state("网球追踪 · " + status)
                    preview.update_frame(frame)
                    next_preview = now + 0.15
                continue
            if now >= next_check:
                animal, confidence = classifier.recognize(frame, 0.65)
                next_check = now + 0.35
                matches = matches + 1 if animal == candidate else 1
                candidate = animal
            if deadline and ((candidate and matches >= 4) or now >= deadline):
                answer = candidate if matches >= 4 else None
                last_subject = answer
                correct_until = now + 2.5 if answer else 0.0
                phrase = SUBJECTS[answer] if answer else UNKNOWN
                recording = recording_for(args, answer or "unknown")
                speaker.announce(phrase, recording)
                status = "正在回答" if not speaker.failed else "音频不可用，见下方文字"
                preview.set_state(status + " · 模拟轮速 0", phrase)
                deadline, resume_at = 0.0, now + 0.6
            if online_answer is not None and online_answer.done():
                text, source = online_answer.result()
                correct_until = now + 2.5 if source else 0.0
                online_answer = None
                paused.clear()
                preview.set_state("等待下一条语音指令 · 模拟轮速 0", text, source)
            if paused.is_set() and not deadline and online_answer is None:
                if speaker.busy.locked():
                    resume_at = now + 0.6
                elif now >= resume_at:
                    paused.clear()
                    preview.set_state("等待下一条语音指令 · 模拟轮速 0", preview.state[1])
            if now >= next_preview:
                show_result(frame, animal, confidence)
                preview.update_frame(frame)
                next_preview = now + 0.15
            if lights is not None:
                lights.publish("correct" if now < correct_until else "idle", now)
        raise RuntimeError("Microphone capture ended")
    finally:
        camera.release()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-dir", type=Path, default=Path("model"))
    parser.add_argument("--asr-model", type=Path, default=Path("vosk-model-small-cn-0.22"))
    parser.add_argument("--dialogue-config", type=Path, help="Qwen zoo JSON configuration")
    parser.add_argument("--knowledge-dir", type=Path, default=Path("knowledge"))
    parser.add_argument("--deepseek-key-file", type=Path, default=DEFAULT_KEY)
    parser.add_argument("--deepseek-model", default=os.environ.get("DEEPSEEK_MODEL", "deepseek-flash"))
    parser.add_argument("--model-zoo", type=Path, help="Enable voice switching to simulated tennis follow")
    parser.add_argument("--camera", default="/dev/video0")
    parser.add_argument("--mic", default="plughw:CARD=Device_1,DEV=0")
    parser.add_argument("--audio-device", default="plughw:CARD=Device,DEV=0")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--rgb-state", default=os.environ.get("DINGDONG_RGB_STATE"),
                        help="Optional state file shared with the H60 bridge")
    args = parser.parse_args()
    knowledge = (QwenDialogue(args.knowledge_dir, args.dialogue_config) if args.dialogue_config
                 else Knowledge(args.knowledge_dir, load_key(args.deepseek_key_file), args.deepseek_model))
    from vosk import KaldiRecognizer, Model, SetLogLevel

    SetLogLevel(-1)
    recognizer = KaldiRecognizer(Model(str(args.asr_model)), 16000)
    preview = Preview()
    handler = preview.handler(
        "图片科普与网球追踪",
        "说「叮咚跟着我」追踪网球，或问「这是什么动物呀？」「这是什么建筑呀？」识图。",
    ) if args.model_zoo else preview.handler()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), handler)
    commands, stopped, paused = SimpleQueue(), Event(), Event()
    speaker = Commentary(args.audio_device, print)
    lights = LightState(args.rgb_state) if args.rgb_state else None
    recorder = None
    try:
        recorder = subprocess.Popen(
            ["arecord", "-q", "-D", args.mic, "-c", "1", "-r", "16000", "-f", "S16_LE", "-t", "raw"],
            stdout=subprocess.PIPE,
        )
        Thread(target=listen, args=(recorder, recognizer, commands, stopped, paused, isinstance(knowledge, QwenDialogue)), daemon=True).start()
        Thread(target=server.serve_forever, daemon=True).start()
        print(f"Preview ready on X5 loopback port {args.port}.", flush=True)
        with ThreadPoolExecutor(max_workers=1) as executor:
            camera_session(args, preview, commands, stopped, paused, speaker, knowledge, executor, lights)
    except KeyboardInterrupt:
        pass
    finally:
        stopped.set()
        if recorder is not None:
            recorder.terminate()
            recorder.wait()
        server.server_close()


if __name__ == "__main__":
    main()
