import asyncio
import random
import subprocess
import os
import textwrap
from PIL import Image, ImageDraw, ImageFont
import edge_tts

os.makedirs("output", exist_ok=True)

topics = [
    {
        "title": "生活中这几个小技巧",
        "content": "生活中有很多实用的小技巧。第一，收纳物品时尽量分类摆放，寻找起来更加方便。第二，出门前列好清单，可以减少遗漏。第三，每天花几分钟整理房间，生活会更加轻松。你还知道哪些实用技巧？"
    },
    {
        "title": "保持好心情的小方法",
        "content": "想让每天过得更加开心，可以试试这几个方法。早上给自己一个微笑，认真吃好每一顿饭，有空出去走走，晚上放下手机早点休息。生活不需要每天都精彩，平平淡淡也很幸福。"
    },
    {
        "title": "三个有趣的生活习惯",
        "content": "分享三个值得养成的小习惯。第一，每天喝水时记得适量补充。第二，随手整理使用过的物品。第三，每天留一点时间给自己。看起来都是小事，坚持下来却能让生活变得更有条理。"
    }
]

topic = random.choice(topics)
title = topic["title"]
content = topic["content"]

async def make_voice():
    communicate = edge_tts.Communicate(
        content,
        "zh-CN-XiaoxiaoNeural",
        rate="+5%"
    )
    await communicate.save("output/voice.mp3")

asyncio.run(make_voice())

W, H = 1080, 1920
img = Image.new("RGB", (W, H), (245, 235, 220))
draw = ImageDraw.Draw(img)

font_path = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"

title_font = ImageFont.truetype(font_path, 82)
body_font = ImageFont.truetype(font_path, 49)

draw.rounded_rectangle(
    (65, 250, 1015, 1660),
    radius=45,
    fill=(255, 250, 240)
)

draw.text((110, 390), title, font=title_font, fill=(90, 65, 45))

lines = textwrap.wrap(content, width=14)

y = 650
for line in lines:
    draw.text((110, y), line, font=body_font, fill=(65, 65, 65))
    y += 100

draw.text(
    (110, 1500),
    "关注我，每天分享生活小知识",
    font=body_font,
    fill=(150, 100, 60)
)

img.save("output/cover.png")

subprocess.run([
    "ffmpeg", "-y",
    "-loop", "1",
    "-i", "output/cover.png",
    "-i", "output/voice.mp3",
    "-c:v", "libx264",
    "-tune", "stillimage",
    "-c:a", "aac",
    "-b:a", "128k",
    "-pix_fmt", "yuv420p",
    "-vf", "scale=1080:1920",
    "-shortest",
    "-movflags", "+faststart",
    "output/douyin_video.mp4"
], check=True)

print("视频生成成功！")
