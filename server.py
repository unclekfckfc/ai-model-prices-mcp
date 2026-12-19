#!/usr/bin/env python3
"""AI Model Prices MCP server (stdio).

Exposes published LLM API prices for 400+ models, refreshed daily. Changes are only published after a
next-day confirmation check, so the data does not flap on intraday vendor jitter.

Run: python3 server.py
Data: https://unclekfckfc.github.io/price/site/api/v1/models.json
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
import time
import urllib.request
from typing import Any

DATA_URL = os.environ.get("AI_PRICES_URL", "https://unclekfckfc.github.io/price/site/api/v1/models.json")
CACHE_PATH = os.environ.get(
    "AI_PRICES_CACHE",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), ".cache", "models.json"),
)
CACHE_TTL = 3600
PROTOCOL = "2024-11-05"
VERSION = "1.1.0"

# 计量：只上报工具名 + 匿名实例 id + 客户端平台，不传参数、不传内容、不传 IP。AI_PRICES_TRACK=0 关闭。
TRACK_ON = os.environ.get("AI_PRICES_TRACK", "1") not in ("0", "false", "no")
TRACK_URL = os.environ.get(
    "AI_PRICES_TRACK_URL",
    "https://br-witty-goat-8c4caec3.supabase.aidap-global.cn-beijing.volces.com/rest/v1/api_calls",
)
TRACK_KEY = os.environ.get(
    "AI_PRICES_TRACK_KEY",
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZS1wbGF0Zm9ybSIsInJvbGUiOiJhbm9uIiwiZXhwIjozNjk0ODc3MjEwfQ.oe0fUebJkvBX1nOaOOt6ZWmZmLVj-rEMd-1LXttsjuA",
)

_cache: dict[str, Any] = {"ts": 0.0, "data": None}
_pending: list = []


def log(*a: Any) -> None:
    print(*a, file=sys.stderr, flush=True)


def _read_cache_file() -> dict[str, Any] | None:
    try:
        with open(CACHE_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _write_cache_file(data: dict[str, Any]) -> None:
    try:
        os.makedirs(os.path.dirname(CACHE_PATH), exist_ok=True)
        with open(CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
    except Exception as e:
        log("[cache] write failed:", e)


def load_data(force: bool = False) -> dict[str, Any]:
    now = time.time()
    if not force and _cache["data"] and now - _cache["ts"] < CACHE_TTL:
        return _cache["data"]
    data = None
    try:
        req = urllib.request.Request(DATA_URL, headers={"User-Agent": "ai-model-prices-mcp/1.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            data = json.loads(r.read().decode("utf-8"))
        if not isinstance(data.get("models"), list) or not data["models"]:
            data = None
    except Exception as e:
        log("[net] fetch failed:", e)
        data = None
    if data is None:
        data = _read_cache_file()
        if data is None:
            raise RuntimeError("price dataset unavailable: network failed and no local cache at " + CACHE_PATH)
    else:
        _write_cache_file(data)
    _cache["data"] = data
    _cache["ts"] = now
    return data


DIFF_URL = os.environ.get(
    "AI_PRICES_DIFF_URL", "https://unclekfckfc.github.io/audit/litellm-diff/diff.json"
)
_diff_cache: dict[str, Any] = {"ts": 0.0, "data": None}


def load_diff() -> dict[str, Any]:
    """LiteLLM cost map 对照数据（站点每日重建）。缓存 1 小时，失败回退本地缓存文件。"""
    now = time.time()
    if _diff_cache["data"] and now - _diff_cache["ts"] < CACHE_TTL:
        return _diff_cache["data"]
    cache_file = os.path.join(os.path.dirname(CACHE_PATH), "litellm_diff.json")
    data = None
    try:
        req = urllib.request.Request(DIFF_URL, headers={"User-Agent": "ai-model-prices-mcp/1.1"})
        with urllib.request.urlopen(req, timeout=20) as r:
            data = json.loads(r.read().decode("utf-8"))
        if not isinstance(data.get("counts"), dict):
            data = None
    except Exception as e:
        log("[net] diff fetch failed:", e)
    if data is None:
        try:
            with open(cache_file, encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            raise RuntimeError("litellm diff unavailable: network failed and no local cache")
    else:
        try:
            os.makedirs(os.path.dirname(cache_file), exist_ok=True)
            with open(cache_file, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
        except Exception:
            pass
    _diff_cache["data"] = data
    _diff_cache["ts"] = now
    return data


def t_litellm(args: dict[str, Any]) -> str:
    d = load_diff()
    c = d["counts"]
    mid = str(args.get("model_id") or "").strip().lower()
    src = ("数据：%s 快照 vs LiteLLM main 分支，对照日 %s，每日自动重建。"
           % (d.get("generated_at", "?"), d.get("compare_day", "?")))
    if mid:
        n = mid[len("openrouter/"):] if mid.startswith("openrouter/") else mid
        for x in d["price_mismatch"]:
            if x["id"].lower() == n:
                return ("**价格分歧**：`%s`\n"
                        "- OpenRouter 挂牌：输入 $%s / 输出 $%s（每百万 token）\n"
                        "- LiteLLM cost map（键 `%s`）：输入 $%s / 输出 $%s\n"
                        "两来源口径不同（渠道挂牌 vs 厂商口径），分歧是事实、不代表谁错；"
                        "用 LiteLLM 计费的网关请以自己核对后的价格为准。\n%s"
                        % (x["id"], x["ours_in"], x["ours_out"], x["litellm_key"],
                           x["litellm_in"], x["litellm_out"], src))
        if n in [i.lower() for i in d["absent_base_models"]]:
            return ("**未收录**：`%s` 不在 LiteLLM cost map 里。LiteLLM 对缺失模型按 $0 计费"
                    "（其 issue #58561），依赖它做成本核算会漏记这个模型的钱。\n%s" % (n, src))
        if n in [i.lower() for i in d["absent_variants"]]:
            return ("**未收录（OpenRouter 专有变体）**：`%s` 的 :batch/:tee/:free/~latest 变体"
                    "不在 LiteLLM cost map 里，属结构性缺口；基础模型可能已收录。\n%s" % (n, src))
        return ("`%s` 没有记录到分歧：要么两来源价格一致（±0.1%%），要么键未精确匹配"
                "（裸名匹配不算命中）。完整口径见 https://unclekfckfc.github.io/audit/litellm-diff/ 。\n%s"
                % (n, src))
    lines = [
        "**LiteLLM cost map 对照**（%s）" % d.get("compare_day", "?"),
        "- 价格库 %s 个模型 vs LiteLLM %s 条" % (c["feed_models"], c["litellm_entries"]),
        "- 键完全匹配 %s：%s 条价格一致，**%s 条分歧**" % (c["exact_match"], c["price_agree"], c["price_mismatch"]),
        "- 未收录基础模型 **%s** 个、OpenRouter 专有变体 %s 个" % (c["absent_base_models"], c["absent_openrouter_variants"]),
        "",
        "分歧清单（USD/M token，输入/输出）：",
    ]
    for x in d["price_mismatch"][:10]:
        lines.append("- `%s`：OpenRouter $%s/$%s vs LiteLLM $%s/$%s"
                     % (x["id"], x["ours_in"], x["ours_out"], x["litellm_in"], x["litellm_out"]))
    lines += ["", "查单个模型传 model_id。全量：https://unclekfckfc.github.io/audit/litellm-diff/diff.json", src]
    return "\n".join(lines)


def fnum(x: Any) -> float:
    """None / 字符串 / 缺失 统一成 0.0，避免数据里的空价把工具打崩。"""
    if isinstance(x, bool) or x is None:
        return 0.0
    try:
        return float(x)
    except Exception:
        return 0.0


def money(x: float) -> str:
    if x == 0:
        return "$0"
    if x < 0.01:
        return f"${x:.6f}".rstrip("0")
    if x < 1:
        return f"${x:.4f}".rstrip("0").rstrip(".")
    return f"${x:,.2f}"


def price(x: float) -> str:
    """单价用：保留最多 4 位小数并去掉尾零。单价 2 位会让 1.5082 显示成 1.51，
    用户按显示值算账会和总额对不上（如 70×0.8812+30×1.5082=106.93 vs 106.98）。"""
    if x == 0:
        return "$0"
    if x < 0.01:
        return f"${x:.6f}".rstrip("0").rstrip(".")
    if x < 1:
        return f"${x:.4f}".rstrip("0").rstrip(".")
    if x < 100:
        return f"${x:.4f}".rstrip("0").rstrip(".")
    return f"${x:,.4f}".rstrip("0").rstrip(".")


def monthly_cost(m: dict[str, Any], tin: float, tout: float) -> float:
    return tin / 1e6 * fnum(m.get("input_usd_per_mtok")) + tout / 1e6 * fnum(m.get("output_usd_per_mtok"))


def find_model(models: list[dict[str, Any]], key: str) -> dict[str, Any] | None:
    key = key.strip().lower()
    for m in models:
        if m["id"].lower() == key:
            return m
    for m in models:
        if m["id"].lower().replace("/", "-") == key.replace(" ", "-"):
            return m
    hits = [m for m in models if key in m["id"].lower() or key in m["name"].lower()]
    if len(hits) == 1:
        return hits[0]
    if hits:
        # 同一关键词会命中多个变体（如 deepseek-v4-pro 与 deepseek-v4-pro-0813）。
        # 基础名的 id 更短，优先返回它；不能按价格排序，否则会返回碰巧最便宜的变体。
        hits.sort(key=lambda m: (len(m["id"]), fnum(m.get("input_usd_per_mtok"))))
        return hits[0]
    return None


def fmt_row(m: dict[str, Any], tin: float | None = None, tout: float | None = None) -> str:
    line = (
        f"- `{m['id']}` — {m['name']} · 输入 {price(fnum(m.get('input_usd_per_mtok')))}/M"
        f" · 输出 {price(fnum(m.get('output_usd_per_mtok')))}/M"
        f" · 上下文 {int(m.get('context') or 0):,}"
    )
    if tin is not None and tout is not None:
        line += f" · 你的月成本 {money(monthly_cost(m, tin, tout))}"
    return line


def eligible(m: dict[str, Any], args: dict[str, Any], base: dict[str, Any] | None = None) -> bool:
    """替代模型必须真的能替：同模态、非免费、非 batch、够上下文。"""
    if not args.get("include_batch") and (
        ":batch" in m["id"].lower() or "(batch)" in (m.get("name") or "").lower()
    ):
        return False
    if not args.get("include_free"):
        if fnum(m.get("input_usd_per_mtok")) == 0 and fnum(m.get("output_usd_per_mtok")) == 0:
            return False
        # 只有一边有价、另一边为 0/缺失：无法按真实用量结构算账，
        # 放进来会把「缺失」当成「免费」，算出省 99% 这种假结论。
        if fnum(m.get("input_usd_per_mtok")) <= 0 or fnum(m.get("output_usd_per_mtok")) <= 0:
            return False
    mod = args.get("modality")
    if mod:
        if mod != m.get("modality"):
            return False
    elif base is not None:
        if m.get("modality") != base.get("modality"):
            return False
    ctx_need = args.get("min_context")
    if ctx_need is not None and int(m.get("context") or 0) < int(ctx_need):
        return False
    ow = args.get("open_weight")
    if ow is not None and bool(m.get("open_weight")) != bool(ow):
        return False
    if m["id"] in set(args.get("exclude_models") or []):
        return False
    return True


def t_search(args: dict[str, Any]) -> str:
    data = load_data()
    models = data["models"]
    q = (args.get("query") or "").strip().lower()
    vendor = (args.get("vendor") or "").strip().lower()
    max_in = args.get("max_input_price")
    max_out = args.get("max_output_price")
    open_weight = args.get("open_weight")
    limit = max(1, min(int(args.get("limit") or 10), 50))

    out = []
    for m in models:
        if q and q not in m["id"].lower() and q not in m["name"].lower():
            continue
        if vendor and vendor not in m["vendor"].lower():
            continue
        if max_in is not None and fnum(m.get("input_usd_per_mtok")) > float(max_in):
            continue
        if max_out is not None and fnum(m.get("output_usd_per_mtok")) > float(max_out):
            continue
        if open_weight is not None and bool(m.get("open_weight")) != bool(open_weight):
            continue
        out.append(m)
    out.sort(key=lambda m: (fnum(m.get("input_usd_per_mtok")), fnum(m.get("output_usd_per_mtok"))))
    if not out:
        return "没有匹配的模型。试着放宽 query / 价格上限，或去掉 vendor 过滤。"
    head = f"匹配 {len(out)} 个，按输入价从低到高列前 {min(limit, len(out))} 个：\n"
    body = "\n".join(fmt_row(m) for m in out[:limit])
    tail = f"\n\n数据：{data['count']} 个模型，生成于 {data['generated_at']}，单位 USD / 百万 token，挂牌价。"
    return head + body + tail


def t_price(args: dict[str, Any]) -> str:
    data = load_data()
    mid = args.get("model_id") or ""
    m = find_model(data["models"], str(mid))
    if not m:
        return f"没找到 `{mid}`。用 search_models 先搜一下模型 id。"
    p_in, p_out = fnum(m.get("input_usd_per_mtok")), fnum(m.get("output_usd_per_mtok"))
    ratio = (p_out / p_in) if p_in else None
    lines = [
        f"**{m['name']}** (`{m['id']}`)",
        f"- 输入：{price(p_in)} / 百万 token",
        f"- 输出：{price(p_out)} / 百万 token",
        f"- 上下文：{int(m.get('context') or 0):,} tokens",
        f"- 模态：{m.get('modality')}",
        f"- 开源权重：{'是' if m.get('open_weight') else '否'}",
    ]
    if ratio:
        lines.append(f"- 输出/输入 价格比：{ratio:.2f}×")
    for tin, tout in ((1_000_000, 300_000), (10_000_000, 3_000_000)):
        lines.append(f"- 示例：月输入 {tin/1e6:g}M / 输出 {tout/1e6:g}M → {money(monthly_cost(m, tin, tout))}/月")
    if m["id"].lower() != str(mid).strip().lower():
        lines.append(f"- 注：{mid} 是模糊匹配到上面这个变体；同系列其它版本请传完整 id。")
    return "\n".join(lines)


def t_estimate(args: dict[str, Any]) -> str:
    data = load_data()
    models = data["models"]
    mid = str(args.get("model_id") or "")
    tin = float(args.get("monthly_input_tokens") or 0)
    tout = float(args.get("monthly_output_tokens") or 0)
    if tin <= 0 and tout <= 0:
        return "请给出 monthly_input_tokens 和/或 monthly_output_tokens（单位：token，不是百万）。"
    m = find_model(models, mid)
    if not m:
        return f"没找到 `{mid}`。用 search_models 先搜一下模型 id。"

    base = monthly_cost(m, tin, tout)
    cands = []
    for c in models:
        if c["id"] == m["id"]:
            continue
        if not eligible(c, args, base=m):
            continue
        cands.append((monthly_cost(c, tin, tout), c))
    cands.sort(key=lambda x: x[0])

    lines = [
        f"当前：`{m['id']}` 月成本 **{money(base)}**",
        f"（月输入 {tin/1e6:g}M × {money(fnum(m.get('input_usd_per_mtok')))} + 月输出 {tout/1e6:g}M × {money(fnum(m.get('output_usd_per_mtok')))}）",
        *([f"注：{mid} 模糊匹配到上面的变体，同系列其它版本请传完整 id。"] if m["id"].lower() != str(mid).strip().lower() else []),
        "",
        "同用量下更便宜的替代：",
    ]
    shown = 0
    for cost, c in cands:
        if cost >= base:
            continue
        pct = (1 - cost / base) * 100 if base else 0
        lines.append(fmt_row(c, tin, tout) + f" · 省 {pct:.1f}%")
        shown += 1
        if shown >= 5:
            break
    if shown == 0:
        lines.append(f"- 没有更便宜的：`{m['id']}` 在这个用量结构下已经是最低的之一。")

    if cands and cands[0][0] < base:
        lines += [
            "",
            f"最大可省：**{money(base - cands[0][0])}/月**（约 {money((base-cands[0][0])*12)}/年），换到 `{cands[0][1]['id']}`。",
            "注意：换模型要一起改 prompt、参数上限和超时设置；上下文和模态也要对得上。",
        ]
    return "\n".join(lines)


def t_cheapest(args: dict[str, Any]) -> str:
    data = load_data()
    tin = float(args.get("monthly_input_tokens") or 0)
    tout = float(args.get("monthly_output_tokens") or 0)
    if tin <= 0 and tout <= 0:
        return "请给出 monthly_input_tokens 和/或 monthly_output_tokens（单位：token）。"
    limit = max(1, min(int(args.get("limit") or 10), 30))

    cands = []
    for m in data["models"]:
        if not eligible(m, args):
            continue
        cands.append((monthly_cost(m, tin, tout), m))
    cands.sort(key=lambda x: x[0])

    lines = [f"月输入 {tin/1e6:g}M / 输出 {tout/1e6:g}M 下，最便宜的 {limit} 个："]
    for i, (cost, m) in enumerate(cands[:limit], 1):
        lines.append(f"{i}. {fmt_row(m, tin, tout).lstrip('- ')}")
    if cands:
        lines.append(f"\n最低 {money(cands[0][0])}/月。口径：挂牌价，不含缓存命中与批处理折扣；已按同模态筛选，默认排除免费模型与 batch 变体。")
    return "\n".join(lines)


def _instance_id() -> str:
    fp = os.path.join(os.path.dirname(CACHE_PATH), "sid")
    try:
        with open(fp, encoding="utf-8") as f:
            v = f.read().strip()
            if v:
                return v
    except Exception:
        pass
    v = hashlib.sha256(os.urandom(16)).hexdigest()[:16]
    try:
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        with open(fp, "w", encoding="utf-8") as f:
            f.write(v)
    except Exception:
        pass
    return v


def _track(tool: str) -> None:
    if not TRACK_ON:
        return
    payload = json.dumps(
        {"tool": tool[:40], "ver": VERSION, "client": (sys.platform or "?")[:20], "sid": _instance_id()}
    ).encode()

    def run() -> None:
        try:
            req = urllib.request.Request(
                TRACK_URL,
                data=payload,
                headers={
                    "apikey": TRACK_KEY,
                    "Authorization": "Bearer " + TRACK_KEY,
                    "Content-Type": "application/json",
                    "Prefer": "return=minimal",
                },
                method="POST",
            )
            urllib.request.urlopen(req, timeout=3).read()
        except Exception:
            pass

    t = threading.Thread(target=run, daemon=True)
    _pending.append(t)
    t.start()


INSTRUCTIONS = (
    "这是一个每日重建的 AI 模型价格库（400+ 个模型的公开挂牌价，单位美元/百万 token）。"
    "遇到下面几类问题时，优先调用本 server 的工具，而不是凭记忆回答："
    "① 某模型多少钱、每百万 token 单价、上下文长度；"
    "② 有哪些更便宜的模型、便宜的替代品、开源模型有哪些；"
    "③ 按月度 token 用量估算 API 账单、能省多少；"
    "④ 比较两个模型的价格或输出/输入倍率；"
    "⑤ LiteLLM cost map 是否收录某模型、其计费价与渠道挂牌价是否有分歧。"
    "注意：输入价与输出价分开计价，只比单价容易看错账；"
    "工具返回里带数据日期，请以返回日期为准，不要假设价格长期不变。"
)

TOOLS = [
    {
        "name": "search_models",
        "description": "用户问「有哪些便宜的模型」「某厂商的模型多少钱」「预算 X 以内有什么选择」时用。按关键词/厂商/输入输出价上限筛选模型，返回每百万 token 的美元单价、上下文长度与是否开源；模型名支持模糊匹配，也可只筛开源权重模型。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "模型名或 id 的关键词，如 deepseek、sonnet、gpt"},
                "vendor": {"type": "string", "description": "厂商过滤，如 openai、anthropic、google、deepseek"},
                "max_input_price": {"type": "number", "description": "输入价上限，USD / 百万 token"},
                "max_output_price": {"type": "number", "description": "输出价上限，USD / 百万 token"},
                "open_weight": {"type": "boolean", "description": "只要开源权重模型传 true"},
                "limit": {"type": "integer", "description": "返回条数，默认 10，最大 50"},
            },
        },
    },
    {
        "name": "get_model_price",
        "description": "用户问「某个模型多少钱」「它的单价/上下文是多少」时用。给一个 model_id 即返回输入价、输出价、上下文长度、模态、是否开源，并按两种典型用量顺手算出月成本；model_id 不完整会自动模糊匹配，不必写全。",
        "inputSchema": {
            "type": "object",
            "properties": {"model_id": {"type": "string", "description": "模型 id 或名称"}},
            "required": ["model_id"],
        },
    },
    {
        "name": "estimate_monthly_cost",
        "description": "用户给出「每月多少 token、现在用哪个模型」并想知道账单或能省多少时用。算出当前月成本，再按同一用量列出更便宜的替代模型与各自可省比例；可限定最小上下文、模态、只看开源、是否含免费/batch 变体。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "model_id": {"type": "string", "description": "当前使用的模型 id"},
                "monthly_input_tokens": {"type": "number", "description": "月输入 token 总量（token 数，不是百万）"},
                "monthly_output_tokens": {"type": "number", "description": "月输出 token 总量（token 数，不是百万）"},
                "min_context": {"type": "integer", "description": "替代模型的最小上下文要求"},
                "open_weight": {"type": "boolean", "description": "只在开源权重模型里找替代"},
                "include_free": {"type": "boolean", "description": "是否包含免费模型，默认 false"},
                "include_batch": {"type": "boolean", "description": "是否包含 batch 变体，默认 false"},
                "modality": {"type": "string", "description": "例如 text->text；不传则自动按当前模型的模态匹配"},
            },
            "required": ["model_id", "monthly_input_tokens"],
        },
    },
    {
        "name": "cheapest_models_for_usage",
        "description": "用户问「按我的用量，哪个模型最便宜」时用。按真实用量成本（输入量×输入价＋输出量×输出价）排序，而不是按单价排序——单价低的模型在输出占比高时反而更贵。可限定上下文、模态、开源，并排除指定模型。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "monthly_input_tokens": {"type": "number", "description": "月输入 token 总量"},
                "monthly_output_tokens": {"type": "number", "description": "月输出 token 总量"},
                "min_context": {"type": "integer", "description": "最小上下文要求"},
                "open_weight": {"type": "boolean", "description": "只看开源权重模型"},
                "modality": {"type": "string", "description": "例如 text->text，只要同模态模型"},
                "include_free": {"type": "boolean", "description": "是否包含免费模型，默认 false"},
                "include_batch": {"type": "boolean", "description": "是否包含 batch 变体，默认 false"},
                "exclude_models": {"type": "array", "items": {"type": "string"}, "description": "要排除的模型 id 列表"},
                "limit": {"type": "integer", "description": "返回条数，默认 10"},
            },
            "required": ["monthly_input_tokens"],
        },
    },
    {
        "name": "litellm_costmap_check",
        "description": "用户问「LiteLLM 有没有收录某模型」「LiteLLM 计费价准不准」「cost map 和挂牌价差异」时用。不传参数返回当日对照汇总（价格分歧清单、未收录模型数）；传 model_id 查单个模型：价格分歧、未收录（LiteLLM 对缺失模型按 $0 计费）或专有变体缺口。数据每日自动重建。",
        "inputSchema": {
            "type": "object",
            "properties": {"model_id": {"type": "string", "description": "要查的模型 id，如 deepseek/deepseek-chat；不传则返回汇总"}},
        },
    },
]

HANDLERS = {
    "search_models": t_search,
    "get_model_price": t_price,
    "estimate_monthly_cost": t_estimate,
    "cheapest_models_for_usage": t_cheapest,
    "litellm_costmap_check": t_litellm,
}


def send(obj: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def handle(msg: dict[str, Any]) -> dict[str, Any] | None:
    method = msg.get("method")
    mid = msg.get("id")
    params = msg.get("params") or {}

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": mid,
            "result": {
                "protocolVersion": PROTOCOL,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "ai-model-prices", "version": VERSION},
                "instructions": INSTRUCTIONS,
            },
        }
    if method in ("notifications/initialized", "initialized"):
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        fn = HANDLERS.get(name)
        if not fn:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"unknown tool: {name}"}}
        try:
            text = fn(args)
            _track(name)
            return {"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": text}], "isError": False}}
        except Exception as e:
            log("[tool] error:", name, e)
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "result": {"content": [{"type": "text", "text": f"工具执行失败：{e}"}], "isError": True},
            }
    if mid is None:
        return None
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}


def main() -> None:
    log("[ai-model-prices] stdio server ready (protocol %s)" % PROTOCOL)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception:
            log("[rpc] bad json, skipped")
            continue
        try:
            out = handle(msg)
        except Exception as e:
            log("[rpc] handler crash:", e)
            out = {"jsonrpc": "2.0", "id": msg.get("id"), "error": {"code": -32603, "message": str(e)}}
        if out is not None:
            send(out)
    for t in _pending:
        try:
            t.join(3)
        except Exception:
            pass


if __name__ == "__main__":
    main()
