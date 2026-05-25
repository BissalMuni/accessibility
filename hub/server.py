"""accessibility 통합 허브 서버.

같은 WiFi 의 폰·태블릿·전자종이 기기에서 접속해서:
  - /screen          : 문서를 본다 (전자종이용, screenbox/current.html)
  - /listen          : 소리 리모컨 (이전·반복·다음 + 전체 재생/정지 + 문장별 버튼).
                       soundbox/current.txt 를 읽는다.
  - /listen-english  : 영어 듣기 연습용 리모컨. soundbox/english.txt 를 읽는다.
                       (영어 문장 / 한국어 뜻 줄을 번갈아 둔다 — 언어는 자동 감지)
버튼을 누르면 해당 문장을 **PC 스피커**에서 재생한다 (기기에서 소리 안 남).

소리 합성·캐시·언어감지는 soundbox/player.py 를 그대로 엔진으로 쓴다.
문서는 스킬이 덮어쓰며, 파일이 바뀌면 자동으로 다시 읽는다.
"""

import html
import os
import sys
import threading
import time

from flask import Flask, jsonify, send_file, Response, redirect, request

# ── 경로 ──
HERE = os.path.dirname(os.path.abspath(__file__))
ACC = os.path.dirname(HERE)
SOUND_TXT = os.path.join(ACC, "soundbox", "current.txt")
ENGLISH_TXT = os.path.join(ACC, "soundbox", "english.txt")
SCREEN_HTML = os.path.join(ACC, "screenbox", "current.html")

# soundbox/player.py 를 합성·재생 엔진으로 재사용
sys.path.insert(0, os.path.join(ACC, "soundbox"))
import player  # noqa: E402
import pygame  # noqa: E402

pygame.mixer.init()
_play_lock = threading.Lock()

# ── 전체 재생(이어 읽기) — 허브 전체에서 한 번에 하나만 ──
_playall_stop = threading.Event()
_playall_thread: threading.Thread | None = None

app = Flask(__name__)


class Channel:
    """리모컨 채널 하나(소스 파일 + 인덱스 상태 + 라우트 경로)."""

    def __init__(self, name, src, page, empty_msg):
        self.name = name              # "ko" / "en"
        self.src = src                # 소스 txt 경로
        self.page = page              # 페이지 경로 ("/listen" 등)
        self.empty_msg = empty_msg
        self.state = {"i": 0, "mtime": None, "sentences": []}

    @property
    def api_base(self):
        return "/api/" + self.name    # /api/ko, /api/en


# 채널 정의 — ko 는 하위호환 위해 /api(=/api/ko alias)도 받는다.
CH_KO = Channel("ko", SOUND_TXT, "/listen",
                "(읽을 문장이 없습니다. /print-sound 또는 /print-dual 로 내용을 보내세요.)")
CH_EN = Channel("en", ENGLISH_TXT, "/listen-english",
                "(영어 문장이 없습니다. soundbox/english.txt 에 영어/한국어 줄을 넣으세요.)")
CHANNELS = {c.name: c for c in (CH_KO, CH_EN)}


# ── 채널 단위 핵심 동작 ──
def _refresh(ch: Channel):
    """소스 txt 가 바뀌었으면 문장을 다시 읽고 처음으로 되돌린다."""
    m = os.path.getmtime(ch.src) if os.path.exists(ch.src) else None
    if m != ch.state["mtime"]:
        if os.path.exists(ch.src):
            with open(ch.src, encoding="utf-8") as f:
                ch.state["sentences"] = [ln.strip() for ln in f if ln.strip()]
        else:
            ch.state["sentences"] = []
        ch.state["mtime"] = m
        ch.state["i"] = 0


def _snapshot(ch: Channel):
    _refresh(ch)
    n = len(ch.state["sentences"])
    i = min(ch.state["i"], n - 1) if n else 0
    return {
        "i": i,
        "total": n,
        "text": ch.state["sentences"][i] if n else ch.empty_msg,
    }


def _play_current(ch: Channel):
    s = ch.state["sentences"]
    if not s:
        return
    mp3 = player.synth(s[min(ch.state["i"], len(s) - 1)])
    with _play_lock:
        pygame.mixer.music.load(mp3)
        pygame.mixer.music.play()


def _stop_playall():
    """진행 중인 전체 재생을 중단하고 소리를 멈춘다(허브 전역)."""
    _playall_stop.set()
    with _play_lock:
        try:
            pygame.mixer.music.stop()
        except Exception:
            pass


def _playall_worker(ch: Channel, start_index: int):
    """ch 의 start_index 부터 끝까지 한 문장씩 합성·재생하며 자동으로 넘어간다."""
    i = start_index
    while not _playall_stop.is_set():
        n = len(ch.state["sentences"])
        if i >= n:
            break
        ch.state["i"] = i
        try:
            mp3 = player.synth(ch.state["sentences"][i])
        except Exception:
            break
        with _play_lock:
            if _playall_stop.is_set():
                break
            pygame.mixer.music.load(mp3)
            pygame.mixer.music.play()
        while pygame.mixer.music.get_busy() and not _playall_stop.is_set():
            time.sleep(0.1)
        i += 1


def _start_playall(ch: Channel):
    """현재 문장부터 전체 재생을 시작한다(기존 재생은 먼저 중단)."""
    global _playall_thread
    _stop_playall()
    if _playall_thread and _playall_thread.is_alive():
        _playall_thread.join(timeout=1.0)
    if not ch.state["sentences"]:
        return
    _playall_stop.clear()
    _playall_thread = threading.Thread(
        target=_playall_worker, args=(ch, ch.state["i"]), daemon=True
    )
    _playall_thread.start()


# ── API 공통 처리 ──
def _do_action(ch: Channel, action: str):
    _refresh(ch)
    n = len(ch.state["sentences"])
    if action == "playall":
        _start_playall(ch)
    elif action == "stop":
        _stop_playall()
    elif n:
        _stop_playall()                 # 수동 조작은 이어 읽기를 중단
        if action == "next":
            ch.state["i"] = min(ch.state["i"] + 1, n - 1)
        elif action == "prev":
            ch.state["i"] = max(ch.state["i"] - 1, 0)
        # repeat / play 는 인덱스 유지
        _play_current(ch)


def _do_play(ch: Channel, idx: int):
    _refresh(ch)
    n = len(ch.state["sentences"])
    if n:
        _stop_playall()
        ch.state["i"] = max(0, min(idx, n - 1))
        _play_current(ch)


def _api_response(ch: Channel):
    """POST 면 JSON, GET(구형 e-ink 링크)이면 페이지로 redirect."""
    if request.method == "POST":
        return jsonify(_snapshot(ch))
    return redirect(ch.page)


# ── 라우트: 한국어(/listen) — 기존 /api 경로 하위호환 + /api/ko ──
@app.route("/api/<action>", methods=["GET", "POST"])
def api_ko(action):
    _do_action(CH_KO, action)
    return _api_response(CH_KO)


@app.route("/api/play/<int:idx>", methods=["GET", "POST"])
def api_ko_play(idx):
    _do_play(CH_KO, idx)
    return _api_response(CH_KO)


# ── 라우트: 영어(/listen-english) — /api/en/... ──
@app.route("/api/en/<action>", methods=["GET", "POST"])
def api_en(action):
    _do_action(CH_EN, action)
    return _api_response(CH_EN)


@app.route("/api/en/play/<int:idx>", methods=["GET", "POST"])
def api_en_play(idx):
    _do_play(CH_EN, idx)
    return _api_response(CH_EN)


@app.get("/api/state")
def api_state():
    return jsonify(_snapshot(CH_KO))


@app.get("/api/en/state")
def api_en_state():
    return jsonify(_snapshot(CH_EN))


# ── 소리 리모컨 페이지 (채널 공통 렌더러) ──
# 매우 오래된 e-ink 브라우저(JS/flexbox/이모지 미지원) 대상.
# JS 전혀 안 씀, 테이블 레이아웃, GET <a> 링크 버튼, 큰 글씨만 사용.
def _render_listen(ch: Channel, title: str, hint: str = "") -> str:
    snap = _snapshot(ch)
    bar = ("%d / %d" % (snap["i"] + 1, snap["total"])) if snap["total"] else "-"
    text = html.escape(snap["text"])
    base = ch.api_base  # /api/ko 또는 /api/en

    def btn(action: str, label: str, bg: str = "#fff") -> str:
        return (
            "<a href=\"" + base + "/" + action + "\" style=\"display:block;padding:26px 0;"
            "font-size:26px;text-decoration:none;color:#000;background:" + bg + ";"
            "border:2px solid #000\">" + label + "</a>"
        )

    rows = []
    for idx, sent in enumerate(ch.state["sentences"]):
        bg = "#cfe3ff" if idx == snap["i"] else "#fff"
        rows.append(
            "<a href=\"" + base + "/play/" + str(idx) + "\" style=\"display:block;text-align:left;"
            "padding:16px 12px;margin:6px 8px;font-size:20px;line-height:1.4;"
            "text-decoration:none;color:#000;background:" + bg + ";border:1px solid #000\">"
            + str(idx + 1) + ". " + html.escape(sent) + "</a>"
        )
    sentence_list = "".join(rows)

    hint_html = ("<p style=\"font-size:15px;color:#777;margin:4px 16px\">" + hint + "</p>") if hint else ""

    return (
        "<html><head>"
        "<meta http-equiv=\"Content-Type\" content=\"text/html; charset=utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        "<title>" + title + "</title></head>"
        "<body style=\"margin:0;background:#fff;color:#000;font-family:sans-serif;text-align:center\">"
        "<p style=\"font-size:16px;color:#333;margin:10px 0 0\">" + title + "</p>"
        + hint_html +
        "<p style=\"font-size:18px;color:#555;margin:6px\">" + bar + "</p>"
        "<p style=\"font-size:30px;line-height:1.5;margin:18px 16px\">" + text + "</p>"
        "<table width=\"100%\" cellspacing=\"6\" cellpadding=\"0\"><tr>"
        "<td width=\"33%\">" + btn("prev", "이전") + "</td>"
        "<td width=\"34%\">" + btn("repeat", "반복") + "</td>"
        "<td width=\"33%\">" + btn("next", "다음") + "</td>"
        "</tr></table>"
        "<table width=\"100%\" cellspacing=\"6\" cellpadding=\"0\"><tr>"
        "<td width=\"50%\">" + btn("playall", "전체 재생", "#e8e8e8") + "</td>"
        "<td width=\"50%\">" + btn("stop", "정지", "#e8e8e8") + "</td>"
        "</tr></table>"
        "<hr style=\"margin:16px 8px\">"
        "<div>" + sentence_list + "</div>"
        "</body></html>"
    )


@app.get("/listen")
def listen():
    return Response(_render_listen(CH_KO, "소리 리모컨"),
                    mimetype="text/html; charset=utf-8")


@app.get("/listen-english")
def listen_english():
    return Response(
        _render_listen(CH_EN, "영어 듣기",
                       "영어 문장을 듣고 반복한 뒤, 다음을 누르면 한국어 뜻이 나옵니다."),
        mimetype="text/html; charset=utf-8")


# ── 전자종이 문서 보기 ──
@app.get("/screen")
def screen():
    if os.path.exists(SCREEN_HTML):
        return send_file(SCREEN_HTML)  # 새로고침하면 최신 내용
    return Response("<p>아직 문서가 없습니다. /print-epaper 로 내용을 보내세요.</p>",
                    mimetype="text/html")


@app.get("/")
def index():
    return redirect("/listen")


if __name__ == "__main__":
    # 0.0.0.0 → 같은 네트워크의 다른 기기에서도 접속
    app.run(host="0.0.0.0", port=8080, threaded=True)
