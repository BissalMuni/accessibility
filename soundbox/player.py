"""soundbox 문장 단위 재생기.

듣기 연습용. 한 문장 읽어주고 멈춘 뒤 키 입력을 기다린다 (자동 진행 안 함).
사용자가 같은 문장을 원하는 만큼 반복해서 듣고, 직접 다음으로 넘긴다.

사용법:
    python player.py "<문서경로.txt>"

문서 형식: 한 줄 = 한 문장 (빈 줄 무시). 한글이 섞인 줄은 한국어 음성,
그 외에는 영어 음성으로 자동 선택한다.
"""

import sys
import os
import time
import asyncio
import hashlib
import msvcrt

import edge_tts
import pygame

# ── 설정 (나중에 바꾸기 쉽게 상단에 모음) ──
# 언어별 음성 (한·영·중·일). 다른 화자로 바꾸려면 여기만 고치면 된다.
VOICES = {
    "ko": "ko-KR-SunHiNeural",     # 한국어
    "en": "en-US-AriaNeural",      # 영어
    "zh": "zh-CN-XiaoxiaoNeural",  # 중국어(표준)
    "ja": "ja-JP-NanamiNeural",    # 일본어
}
DEFAULT_LANG = "en"
RATE = "-10%"                       # 듣기 연습용으로 살짝 느리게
CACHE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache")


def detect_lang(text: str) -> str:
    """줄의 문자 구성으로 언어를 추정한다.
    가나(히라가나/가타카나)가 있으면 일본어, 한글이 있으면 한국어,
    한자만 있으면 중국어, 그 외(라틴 문자 등)는 기본 언어."""
    has_kana = any("぀" <= c <= "ヿ" for c in text)
    has_hangul = any("가" <= c <= "힣" for c in text)
    has_han = any("一" <= c <= "鿿" for c in text)
    if has_kana:
        return "ja"
    if has_hangul:
        return "ko"
    if has_han:
        return "zh"
    return DEFAULT_LANG


async def _synth(text: str, voice: str, out: str) -> None:
    await edge_tts.Communicate(text, voice, rate=RATE).save(out)


def synth(text: str) -> str:
    """문장을 합성해 mp3 경로를 반환. 같은 문장은 캐시 재사용 (반복 재생 빠름)."""
    voice = VOICES.get(detect_lang(text), VOICES[DEFAULT_LANG])
    key = hashlib.md5(f"{voice}|{RATE}|{text}".encode("utf-8")).hexdigest()
    out = os.path.join(CACHE_DIR, key + ".mp3")
    if not os.path.exists(out):
        asyncio.run(_synth(text, voice, out))
    return out


def play_interruptible(path: str):
    """mp3 를 재생하되, 도중에 키가 눌리면 멈추고 그 키를 반환.
    끝까지 재생되면 None 을 반환."""
    pygame.mixer.music.load(path)
    pygame.mixer.music.play()
    while pygame.mixer.music.get_busy():
        if msvcrt.kbhit():
            k = msvcrt.getch()
            pygame.mixer.music.stop()
            return k
        time.sleep(0.03)
    pygame.mixer.music.unload()
    return None


# 키 입력 → 동작 매핑
NEXT_KEYS = {b"\r", b"n", b"N"}        # Enter, n
REPEAT_KEYS = {b" ", b"r", b"R"}       # Space, r
PREV_KEYS = {b"p", b"P"}               # p
QUIT_KEYS = {b"q", b"Q", b"\x1b"}      # q, Esc


def classify(key):
    """일반 키와 화살표 키(0xe0 prefix)를 동작 문자열로 변환."""
    if key in (b"\xe0", b"\x00"):           # 확장키: 다음 바이트가 실제 키
        ext = msvcrt.getch()
        if ext == b"M":                      # → 오른쪽
            return "next"
        if ext == b"K":                      # ← 왼쪽
            return "prev"
        return "unknown"
    if key in NEXT_KEYS:
        return "next"
    if key in REPEAT_KEYS:
        return "repeat"
    if key in PREV_KEYS:
        return "prev"
    if key in QUIT_KEYS:
        return "quit"
    return "unknown"


def wait_command():
    """문장 재생이 끝난 뒤 사용자 명령을 기다린다."""
    while True:
        action = classify(msvcrt.getch())
        if action != "unknown":
            return action


def main():
    # 콘솔(cp949)에서 한·중·일 문장을 찍어도 깨지지 않게 출력 인코딩을 UTF-8 로 고정
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    if len(sys.argv) < 2:
        print("사용법: python player.py \"<문서경로.txt>\"")
        sys.exit(1)

    path = sys.argv[1]
    if not os.path.exists(path):
        print(f"파일이 없습니다: {path}")
        sys.exit(1)

    os.makedirs(CACHE_DIR, exist_ok=True)
    with open(path, encoding="utf-8") as f:
        sentences = [ln.strip() for ln in f if ln.strip()]
    if not sentences:
        print("읽을 문장이 없습니다.")
        sys.exit(1)

    pygame.mixer.init()

    title = os.path.basename(path)
    print("=" * 60)
    print(f"  speakbox  ·  {title}  ·  총 {len(sentences)}문장")
    print("  [Enter/n/→] 다음   [Space/r] 반복   [p/←] 이전   [q] 종료")
    print("=" * 60)

    i = 0
    while 0 <= i < len(sentences):
        text = sentences[i]
        print(f"\n[{i + 1}/{len(sentences)}] {text}")
        mp3 = synth(text)
        key = play_interruptible(mp3)
        action = classify(key) if key is not None else wait_command()

        if action == "next":
            i += 1
        elif action == "prev":
            i = max(0, i - 1)
        elif action == "quit":
            break
        # repeat / unknown → 같은 i 유지하며 다시 재생

    print("\n끝. 종료합니다.")
    pygame.mixer.quit()


if __name__ == "__main__":
    main()
