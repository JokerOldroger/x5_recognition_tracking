# 动物园上海话问答实施计划

1. 使用现有 Vosk 识别普通话。启用动物园配置后，将一般话语交给导游，识图、跟球和停止口令优先。
2. 由本地分类器确认动物，以当前对象检索资料。Qwen Plus 接收问题、对象、候选资料和最近六轮对话，依照 zoo-shanghai.md 生成简短沪语回答。首次成功回答以“哈喽呀”开场。
3. 将回答交给 Qwen3-TTS-Flash 的上海话音色 Jada，用 ALSA 播放。播放完成后恢复监听。语音合成失败时网页仍展示文本。
4. 在 X5 的项目目录执行下列命令。脚本将输入的北京百炼密钥保存为仅当前用户可读写的 ~/.config/dingdong/qwen.key。模型文件、摄像头和麦克风沿用已部署环境。

```bash
bash configure-qwen.sh
python3 -m dingdong.animal_dialogue --dialogue-config dialogue/qwen-zoo.json
```

若原启动命令指定了模型目录或音频设备，保留其参数，再追加 --dialogue-config dialogue/qwen-zoo.json。

实机验收时先说“叮咚，我们到动物园啦”，听开场白。再问“为什么讲上海话”，确认回答衔接前一轮。展示动物卡并问“这是什么动物”，确认原识图讲解，然后问“它吃什么”，检查扬声器沪语播报与页面文字。最后断网重试，检查提示并确认恢复监听。
