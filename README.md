# 叮咚 X5 上位机完整代码

整合日期为 2026 年 10 月 25 日，版本为 x5-20261025-final。

适用环境为 RDK X5、官方 Ubuntu 22.04、TROS Humble、USB 摄像头，以及通过 USB 通信口连接的 H60 控制板。默认串口 /dev/ttyACM0，115200 波特率。板子已有 pyserial 时不必重新安装。

## 已整合功能

- 接收官方 hand_gesture_detection 的识别结果，默认话题 /hobot_hand_gesture_detection。
- 比耶时转圈再点头，张开手掌时摇头再后退。
- 拇指向左或向右时，先转向、短暂停顿，再向前走一小段。转向按时间控制，需要按实车调整，不保证固定角度。
- 上电遥控。识别程序启动后单按 START 申请，确认后进入手势模式。再次按 START 退出。其他手柄操作仍可接管。
- 输出 H60 保存的退出原因和手柄数据，便于排查无人操作时退出的问题。
- 摄像头启动前等待系统时间有效并稳定五秒。等待不会在三分钟后退出，时间满足条件后自动继续。此脚本只检查时间，不负责校时。
- 保留过期视觉消息过滤、手势稳定确认、重复触发限制和视觉中断停车。

蜂鸣器和 START 事件由 H60 固件实现。本包与当前使用的 dingdong_exit_diagnostics.hex 配套。开机短音只表示 H60 已启动，不能表示 X5 已就绪。进入手势模式两声短音，退出一声长音，申请过期或控制通信超时三声短音。刚开机应等 X5 摄像头和识别启动后再按 START。

## 更新现有 X5

完整包内不包含 config.json，只提供 config.example.json，避免解压时覆盖板子上已经调好的参数。prepare_config.py 会备份原配置，补齐缺少的字段，保留串口和动作参数，并设置上电遥控及启用 START 申请。

将 dingdong_x5_latest_20261025.zip 上传到 /home/sunrise。先架空轮子，再执行。

```bash
sudo systemctl stop dingdong
python3 -m zipfile -e /home/sunrise/dingdong_x5_latest_20261025.zip /home/sunrise/dingdong_x5
cd /home/sunrise/dingdong_x5
python3 prepare_config.py
sudo bash install_service.sh
sudo systemctl start dingdong
sudo journalctl -b -u dingdong -n 30 -f -o cat
```

prepare_config.py 如果提示配置校验失败，先修正所报告的参数，不要继续启动运动。

新板首次安装也可以使用上述步骤。原配置不存在时，prepare_config.py 使用代码内默认值创建 config.json。示例配置供查看，不必手动复制。

看到 Fresh gesture messages received 表示上位机收到了有效视觉消息。此时单按 START，两声短音后可以测试手势。MCU granted host control 表示 H60 已确认控制权。Victory: turn then nod 表示动作已触发；末尾附带 recognition only, no motion 时表示只识别、不执行动作。

日志窗口按 Ctrl+C 只退出日志查看。若误按 Ctrl+S 导致终端暂停，可以用 Ctrl+Q 恢复显示。

## 动物图片科普

将单张动物照片对准摄像头预览中的方框。连续四次识别到同一种动物后，USB 扬声器会播放中文科普。同一张图持续出现在画面里时只播一次。支持狗、猫、狮子、老虎、大象、大熊猫、小熊猫、斑马、王企鹅和棉尾兔图片。程序通过 OpenCV 在 CPU 上运行，模型准备好后可以离线使用。

在 Linux 安装 OpenCV 和音频依赖，并准备 ONNX Model Zoo 的 SqueezeNet 1.1 模型：

```bash
sudo apt install python3-opencv espeak-ng alsa-utils
mkdir -p ~/animal-model
curl -fL https://media.githubusercontent.com/media/onnx/models/main/validated/vision/classification/squeezenet/model/squeezenet1.1-7.onnx -o ~/animal-model/squeezenet1.1-7.onnx
curl -fL https://cdn.jsdelivr.net/gh/onnx/models@main/validated/vision/classification/synset.txt -o ~/animal-model/synset.txt
```

离线 X5 可以从电脑拷贝这两个文件到 `~/animal-model`，并用同架构的 Ubuntu 22.04 安装包准备依赖。进入项目目录后可单独测试扬声器、用已保存的照片试播，或在图形会话里打开摄像头：

```bash
python3 -m dingdong.speech
python3 -m dingdong.animal_guide --image /path/to/animal.jpg
python3 -m dingdong.animal_guide --camera /dev/video0
```

如果摄像头被手势服务或其他预览程序占用，先结束占用摄像头的程序。按 Q 或 Esc 退出预览。没有显示器时，在摄像头命令后加 `--no-preview`，按 Ctrl+C 退出。若默认扬声器没有声音，用 `aplay -l` 查看声卡号及设备号，再添加例如 `--audio-device plughw:1,0`。测试画面时可以加 `--mute`。该程序独立运行，不连接 H60。

### 上海东方明珠

在模型目录下放置 `landmarks/oriental-pearl/*.jpg` 参考照片后，程序会离线比对图片特征，匹配时播报东方明珠的中文讲解。放到镜头前的实际卡片图片也可以作为参考图加入目录，重启程序后生效。识别范围取决于参考照片，新角度、插画或大幅裁剪的图片可能需要添加对应参考图。离线播报文件放在模型目录的 `audio/oriental-pearl-tower.wav`。

可问“这是什么建筑呀”“这是什么塔”或“介绍一下”。讲解中的位置及高度来自[上海市政府介绍](https://english.shanghai.gov.cn/en-ScenicSpots/20231205/19a5f5184eca45728fd57a4d4c8efc61.html)。

### 语音提问与浏览器预览

已部署的 X5 可通过 `~/animal-guide/run-dialogue.sh` 启动。它用离线 Vosk 普通话模型监听“这是什么动物呀”“它叫什么”等问题，用提问后的连续画面确认动物，再播放对应的 WAV。播报时暂停识别语音。设备可以用 `--mic`、`--audio-device` 和 `--camera` 指定。

从 Windows 的项目目录启动并转发预览端口：

```powershell
ssh -t -o ExitOnForwardFailure=yes -L 8765:127.0.0.1:8765 -i .codex-vm/id_vm_admin sunrise@192.168.127.10 ~/animal-guide/run-dialogue.sh
```

保持 SSH 窗口打开，在 Windows 浏览器访问 `http://127.0.0.1:8765`。按 Ctrl+C 停止。画面中的方框是分类区域，标签显示动物类别和模型分数。

如果 X5 已同时部署网球追踪，可将 SSH 命令末尾改为 `~/animal-guide/run-interactive.sh`。说“叮咚跟着我”切到网球追踪，说“这是什么动物呀”清零模拟轮速并切到动物识别。回答后等待下一条口令，也可以说“停下来”退出跟球状态。此入口在浏览器显示模拟轮速，不向 H60 发送指令。

### DeepSeek 在线科普问答

识别到动物或东方明珠后，可以问“它有多高”“它吃什么”等后续问题。程序从 X5 的 `~/animal-guide/knowledge/<主题>/` 读取资料，向 DeepSeek 发送识别主题、提问文字及少量候选资料。模型只选择资料编号，页面回显对应的原文和文件名。摄像头画面和麦克风录音在 X5 本地处理。原有识图和预录讲解可离线使用，联网补充回答显示在页面，也可以用浏览器的“朗读资料回答”按钮播放。

在 X5 上配置 API 密钥，输入时终端不会显示。也可用环境变量 `DEEPSEEK_API_KEY`。默认使用 `deepseek-flash`，可通过 `--deepseek-model` 指定模型。

```bash
umask 077
mkdir -p ~/.config/dingdong
read -rs -p 'DeepSeek API key: ' key
printf '%s\n' "$key" > ~/.config/dingdong/deepseek.key
unset key
chmod 600 ~/.config/dingdong/deepseek.key
```

重启交互程序。资料目录结构示例为 `knowledge/oriental-pearl-tower/01-shanghai.md`、`knowledge/dog/feeding.txt`。资料使用 UTF-8 的 `.md` 或 `.txt`，每行写一条审核过、适合直接展示给儿童的完整答案，建议不超过 220 字。可从 Windows 项目目录把本地 `knowledge` 目录上传到 X5，`X5_IP` 换成有线或热点地址：

```powershell
scp -r -i .codex-vm/id_vm_admin .\knowledge sunrise@X5_IP:animal-guide/
```

上传后下一次提问会读取新资料，无需重启。PDF、Word 文件先整理为上述文本格式。资料用于检索问答，上传不会重新训练模型。请放入允许发送给 DeepSeek 的科普资料。

## H60 S6 全灯状态

灯光默认暖黄 `(255,192,80)`。成功识图或找到知识资料后显示淡绿 `(155,255,170)` 2.5 秒，网球追踪模式显示橙色 `(255,105,20)`。停止跟球、无法确认答案或状态失效后回到暖黄。

X5 交互程序与持有串口的 `dingdong` 服务使用同一个 `DINGDONG_RGB_STATE` 绝对路径，例如 `/home/sunrise/animal-guide/runtime/rgb-state`。通过服务环境变量为桥接程序配置该路径，启动交互程序时使用同一环境变量或 `--rgb-state`。两者必须能以服务用户读写该路径。启用前先完成 H60 固件集成。

将 `firmware/h60_rgb.c` 和 `firmware/h60_rgb.h` 加入 H60 固件工程。用板上 S6 的实际驱动实现 `H60RgbFill`，将 RGB 颜色写给所有灯珠，并按灯带规格设置灯珠数量及颜色顺序。初始化驱动后调用 `h60_rgb_init`，周期调用 `h60_rgb_tick`。在 CRC 校验成功后的串口分发里，把 `0x18` 的三字节 RGB 载荷交给 `h60_rgb_set`，用原协议格式返回 `0x98` ACK，状态字节使用函数返回值，模式使用当前模式，剩余载荷填零。灯光命令不参与运动授权或运动看门狗。约两秒未收到灯光命令时固件回到暖黄。

## 动作参数

默认轮速为 120 mm/s。比耶转圈三秒，再点头。张开手掌先摇头，再后退 0.6 秒。左右指默认转向 0.6 秒，停顿 0.2 秒，再以 120 mm/s 前进 0.8 秒。旧配置中的已有校准值会保留，实际数值以板子的 config.json 为准。

手势需稳定保持，建议保持一秒。相同手势持续不放只触发一次，收回手约一秒后再做。完整手部要出现在摄像头画面内。

## 文件说明

| 文件 | 用途 |
|---|---|
| run.sh | 启动时间检查、官方识别程序和上位机 |
| wait_clock.py | 等待有效且稳定的系统时间 |
| install_service.sh | 安装和启用开机服务 |
| prepare_config.py | 初始化或合并当前配置 |
| config.example.json | 默认配置示例 |
| dingdong/bridge.py | 识别订阅、动作调度、控制申请和诊断日志 |
| dingdong/core.py | 通信帧、手势确认和动作阶段 |
| dingdong/transport.py | 串口请求、回复和退出原因查询 |
| dingdong/cli.py | 单独调试串口和动作 |
| apply_*_update.py | 旧版配置迁移工具，新整合包使用 prepare_config.py 即可 |
| tests/ | 无需 ROS 和实机的自动测试 |
| RELEASE.json | 版本、兼容固件和验证信息 |

## 测试与已知情况

在项目目录运行 python3 -m unittest discover -s tests。测试不需要连接机器人，也不替代实机测试。

实机已观察到成功申请控制、有效视觉消息和比耶动作触发。此前摄像头曾出现 Invalid v4l2 format 并退出，后续独立摄像头测试及整套程序测试没有复现。该间歇性问题尚未确认根治，本包未修改官方摄像头驱动。日志中的退出原因应结合当时的实际操作判断。

若摄像头停止供图，上位机会取消动作并发送零速。识别进程存在但摄像头子进程退出时，服务可能仍显示运行，须结合 No fresh vision 和相机错误判断。服务不会自动重启整个识别程序，避免意外重新申请控制。无网络且系统时间始终不正确时，会持续等待，需要先解决系统时间。

本包仅包含 X5 上位机代码、配置示例、说明和测试，不包含 STM32 源码、烧录固件或 /opt/tros 中的模型和算法安装包。当前配套 H60 固件已烧录时无需再次烧录。

## 绿色网球追踪测试

已部署的 X5 可以通过 SSH 转发在 Windows 浏览器查看实时追踪。先退出占用摄像头的动物问答，然后在 Windows 项目目录运行：

```powershell
ssh -t -o ExitOnForwardFailure=yes -L 8765:127.0.0.1:8765 -i .codex-vm/id_vm_admin sunrise@192.168.127.10 ~/tennis-guide/run-tennis.sh --camera /dev/video0 --web-port 8765 --records live-tracks.jsonl
```

浏览器打开 `http://127.0.0.1:8765`。橙框是 HSV 检出的候选球，绿框和编号是 ByteTrack 确认的轨迹。按 Ctrl+C 结束，逐帧记录保存在 X5 的 `~/tennis-guide/live-tracks.jsonl`。

测试入口用 OpenCV 对相机或视频画面做 HSV 分割，按面积、圆度和长宽比筛出黄绿色球框。轮廓圆度与长宽比的乘积作为候选分数，交给 [RDK Model Zoo 的官方 ByteTrack](https://github.com/D-Robotics/rdk_model_zoo/blob/main/samples/vision/bytetrack/runtime/python/README.md) 关联相邻帧。每帧都推进跟踪器，暂时丢球时可以保留待恢复的轨迹。整个测试在 CPU 上运行，无需下载 BPU 模型。入口只处理视频、预览和记录。

在 RDK X5 的 Ubuntu 22.04 上，从项目根目录准备依赖和官方源码：

```bash
sudo apt install git build-essential python3-dev python3-venv python3-opencv python3-scipy
python3 -m venv --system-site-packages ~/venvs/dingdong-tennis
source ~/venvs/dingdong-tennis/bin/activate
python -m pip install 'numpy>=1.22,<1.24' wheel Cython 'lap==0.5.12'
python -m pip install --no-build-isolation 'cython-bbox==0.1.5'
git clone --depth 1 --filter=blob:none --sparse https://github.com/D-Robotics/rdk_model_zoo.git "$HOME/rdk_model_zoo"
git -C "$HOME/rdk_model_zoo" sparse-checkout set samples/vision/bytetrack/runtime/python
```

先用包含滚动网球的视频回放。SSH 下可直接生成带框的 MP4 和逐帧 JSONL：

```bash
python -m dingdong.tennis_tracking --model-zoo "$HOME/rdk_model_zoo" \
  --input tennis.mp4 --output tracked.mp4 --records tracks.jsonl
```

实机测试时，把摄像头路径换成你的 USB 摄像头。如果叮咚服务正在使用同一个设备，先停掉服务以释放摄像头，测试结束后再启动原服务。有桌面环境时可以加 `--preview`，按 Q 或 Esc 退出。

```bash
python -m dingdong.tennis_tracking --model-zoo "$HOME/rdk_model_zoo" \
  --camera /dev/video0 --max-frames 300 --output live.mp4 --records live.jsonl
```

JSONL 保留 `frame`、`candidates` 和 `tracks`。每条轨迹包含 `track_id`、原图像素框 `bbox_xyxy`、球心 `center_xy` 和形状分数。新增的 `frame_size_px` 按宽、高存储，`candidate_boxes` 按 `[x1, y1, x2, y2, score]` 记录送入 ByteTrack 前的候选。候选为零时可检查 HSV 阈值和最小面积。有候选但没有轨迹时，可结合前后帧检查轨迹确认和关联。球过远、运动模糊、相邻帧球框重叠太低或场景里有同色圆物时，可能丢轨、换 ID 或误检。

`timing_ms` 分别记录读取画面、检测和跟踪更新的本机耗时，可用同一段录像比较优化前后的各阶段。`read` 包含等待摄像头或解码视频的时间。检测复用该视频流的 HSV 和掩膜缓冲区。同一条流使用固定分辨率，分辨率在中途变化时，程序报告出错帧并结束本次处理。

## Qwen 动物园上海话问答

在原交互启动命令后追加 `--dialogue-config dialogue/qwen-zoo.json` 即启用 Qwen；不传此参数仍使用原 DeepSeek 资料选择流程。启动工作目录应为项目根目录。部署时同时上传 `dingdong/` 和 `dialogue/`。

配置入口为 `dialogue/qwen-zoo.json`：模型默认为 `qwen-plus`，北京服务地址可按百炼账号实际地域修改，API Key 与服务地域必须匹配。密钥不写入仓库，通过 `DASHSCOPE_API_KEY` 或 `~/.config/dingdong/qwen.key` 读取。在 X5 的 Bash 终端执行：

```bash
umask 077
mkdir -p ~/.config/dingdong
read -rs -p 'Qwen API Key: ' qwen_key
printf '%s\n' "$qwen_key" > ~/.config/dingdong/qwen.key
unset qwen_key
chmod 600 ~/.config/dingdong/qwen.key
```

在阿里云百炼控制台 https://bailian.console.aliyun.com/ 创建密钥。角色学习文档是 `dialogue/zoo-shanghai.md`，修改后重启生效；文档是提示词示例，不是模型训练。可说“叮咚，我们到动物园啦”，无需先识图即可提问；首次成功生成回答时提示词要求以“哈喽呀”开场。动物识别和预录讲解沿用原流程，后续问题由 Qwen 结合主题资料与最近六轮对话生成，页面标注为生成内容。没有资料时允许一般动物常识，不编造现场路线或动物动作。重启清除会话记忆。

配置中的 qwen3-tts-flash 使用 Jada 音色合成 WAV，由 X5 扬声器自动播放。麦克风使用普通话 Vosk，播放期间暂停收音。X5 配置和验收见 [动物园接入计划](dialogue/PLAN.md)。
