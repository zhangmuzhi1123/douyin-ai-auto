#!/usr/bin/env python3
"""V8.0 content planning and feedback loop for Douyin short videos.

This module does not claim access to Douyin's private trending feed. It rotates
through a curated content strategy and learns from metrics supplied by the
account owner (or a future authorized analytics integration).
"""
import argparse
import json
import random
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_FILE = ROOT / "content_performance.json"
PACKAGES = ROOT / "output" / "content_packages"

STRATEGIES = {
    "深海发光生物": {
        "series": "一分钟探索深海",
        "angles": ["发光究竟有什么生存作用", "深海生命如何寻找同伴", "黑暗海域里的捕食与伪装"],
        "hooks": ["如果没有阳光，深海生物靠什么照亮黑暗？", "你以为深海一片漆黑？其实那里有自己的光之语言。", "这种光不是为了好看，而是为了活下去。"],
        "cta": "你还想了解哪一种深海生物？",
        "tags": ["深海", "海洋生物", "自然科普", "冷知识", "科学探索"],
        "cover": "深海为什么会发光"
    },
    "宇宙深空探索": {
        "series": "一分钟认识宇宙",
        "angles": ["遥远星光如何带我们回到过去", "恒星与星云的演化关系", "人类如何观测遥远宇宙"],
        "hooks": ["当你看到遥远星系时，你看到的可能是数百万年前的样子。", "宇宙深处的一束光，可能走了极其漫长的旅程才抵达地球。", "我们抬头看到的星空，其实藏着宇宙的时间密码。"],
        "cta": "下一期想探索哪一个宇宙谜题？",
        "tags": ["宇宙", "天文", "科学科普", "星空", "冷知识"],
        "cover": "仰望星空是在看过去"
    },
    "远古文明遗迹": {
        "series": "遗迹里的历史线索",
        "angles": ["考古学家如何验证遗迹年代", "古代建筑反映了怎样的社会组织", "科技如何帮助发现隐藏遗址"],
        "hooks": ["一块不起眼的石头，可能藏着一座古城的线索。", "古代遗迹不会自己讲故事，考古学家如何还原真相？", "我们熟悉的历史，可能还藏在地下。"],
        "cta": "你最想了解哪一个古文明？",
        "tags": ["历史", "考古", "古文明", "历史科普", "人文"],
        "cover": "古遗迹藏着什么秘密"
    },
    "野生动物奇观": {
        "series": "一分钟认识野生动物",
        "angles": ["动物如何适应极端环境", "迁徙与群体协作的生存意义", "动物特殊感官的真实作用"],
        "hooks": ["动物世界里，看似普通的行为可能是生存绝技。", "它们为什么要长途迁徙？答案不只是寻找食物。", "大自然没有多余的设计，每一种本领都有来由。"],
        "cta": "下一期想看哪一种野生动物？",
        "tags": ["野生动物", "自然观察", "动物科普", "生态", "冷知识"],
        "cover": "动物的生存绝技"
    }
}

def load_data():
    try:
        data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("metrics", {})
            data.setdefault("history", [])
            return data
    except (OSError, json.JSONDecodeError):
        pass
    return {"metrics": {}, "history": []}

def save_data(data):
    DATA_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

def _topic_score(topic, data, history):
    metric = data.get("metrics", {}).get(topic, {})
    # Favor topics with measured positive engagement, while keeping exploration.
    views = max(0, float(metric.get("views", 0) or 0))
    likes = max(0, float(metric.get("likes", 0) or 0))
    comments = max(0, float(metric.get("comments", 0) or 0))
    shares = max(0, float(metric.get("shares", 0) or 0))
    follows = max(0, float(metric.get("follows", 0) or 0))
    completion = max(0, min(1, float(metric.get("completion_rate", 0) or 0)))
    engagement = (likes + comments * 2 + shares * 3 + follows * 4) / max(views, 1)
    measured = min(0.12, engagement * 2.0 + completion * 0.08)
    recent = [x.get("topic") for x in history[-8:]]
    repetition_penalty = 0.12 * recent.count(topic)
    return measured - repetition_penalty + random.uniform(0, 0.035)

def select_topic(topic_names):
    data = load_data()
    valid = [t for t in topic_names if t in STRATEGIES]
    if not valid:
        valid = list(STRATEGIES)
    history = data.get("history", [])
    chosen = max(valid, key=lambda t: _topic_score(t, data, history))
    return chosen

def build_brief(topic):
    cfg = STRATEGIES.get(topic, STRATEGIES["野生动物奇观"])
    angle = random.choice(cfg["angles"])
    hook = random.choice(cfg["hooks"])
    return {
        "topic": topic,
        "series": cfg["series"],
        "angle": angle,
        "hook": hook,
        "narrative": "强钩子开场 → 具体事实/现象 → 原因解释 → 有记忆点的结尾",
        "cta": cfg["cta"],
        "title": hook.rstrip("？。！"),
        "cover_text": cfg["cover"],
        "hashtags": cfg["tags"],
        "strategy_note": "基于账号栏目策略与已录入表现数据选题；不是实时抖音热榜数据。"
    }

def save_package(brief, stamp):
    PACKAGES.mkdir(parents=True, exist_ok=True)
    path = PACKAGES / f"package_{stamp}.json"
    path.write_text(json.dumps(brief, ensure_ascii=False, indent=2), encoding="utf-8")
    return path

def record_metrics(topic, values):
    data = load_data()
    old = data["metrics"].get(topic, {})
    old.update(values)
    old["updated_at"] = datetime.now().isoformat(timespec="seconds")
    data["metrics"][topic] = old
    save_data(data)

def record_publish(topic, stamp, package_path):
    data = load_data()
    data.setdefault("history", []).append({
        "topic": topic, "stamp": stamp, "package": str(package_path),
        "created_at": datetime.now().isoformat(timespec="seconds")
    })
    data["history"] = data["history"][-100:]
    save_data(data)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Record Douyin post performance metrics.")
    parser.add_argument("--topic", required=True, choices=list(STRATEGIES))
    parser.add_argument("--views", type=float, default=0)
    parser.add_argument("--likes", type=float, default=0)
    parser.add_argument("--comments", type=float, default=0)
    parser.add_argument("--shares", type=float, default=0)
    parser.add_argument("--follows", type=float, default=0)
    parser.add_argument("--completion-rate", type=float, default=0,
                        help="Completion rate as a fraction, e.g. 0.32 for 32%%")
    args = parser.parse_args()
    record_metrics(args.topic, {
        "views": args.views, "likes": args.likes, "comments": args.comments,
        "shares": args.shares, "follows": args.follows,
        "completion_rate": args.completion_rate
    })
    print(f"Saved performance metrics for: {args.topic}")
