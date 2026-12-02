# -*- coding: utf-8 -*-
"""いま喋っている文字に合わせて、アバターの口の形を出す（VOICEVOX の audio_query から）。

Lip-sync for an avatar from VOICEVOX's ``/audio_query``: the synthesizer already knows which vowel sounds
when and for how long, so the mouth does not have to guess.

## なぜ「文字に合わせて」が作れるのか（推測ではなく、合成器が知っている）

VOICEVOX の `/audio_query` は、読み上げる前に**モーラごとの音素長**を返す。実測
（`text="やっほー、ご主人様。" speaker=1`・2026-09-01）:

    ヤ  vowel=a   consonant_length=0.0938  vowel_length=0.1502
    ッ  vowel=cl  consonant_length=None    vowel_length=0.0790
    ホ  vowel=o   consonant_length=0.0978  vowel_length=0.1108
    オ  vowel=o   consonant_length=None    vowel_length=0.1736
    、  vowel=pau                          vowel_length=0.3191

つまり**どの母音が・いつ・何秒鳴るか**は、鳴らす前から全部判っている。
ここはその並びを持って、時刻を渡されたらその瞬間の口の形を返すだけの場所。
並びが無い音（外から来た WAV）の時は `いまの口()` が None を返すので、呼び側が別の手当てを選ぶ。

## 形は三つしかない

口の morph は `口あ` `口い` `口う` の三つだけ（全 15 視素は要らない）。5 母音を「開き」と「丸め」で畳む:

    a  大きく開く            → 口あ
    i  横に引く              → 口い
    u  すぼめる              → 口う
    e  i と a の間           → 口い を主に、口あ を少し
    o  u と a の間（丸い）   → 口う を主に、口あ を少し
    N（ん）                  → ほぼ閉じ（鼻音）
    cl（っ）・pau（間）      → 閉じる

⚠ **選ばなかった形は 0 を明示して返す。**姿の側に前の形が残ると、閉じているつもりの口が半開きで固まる。

## 使い方

    並び = 並べる(audio_query の JSON)      # 合成した時に
    次に鳴る(並び)                           # 預ける（まだ口は動かない）
    鳴らし始めた()                           # 鳴り出した瞬間に時計を始める
    いまの口()                               # 描くたびに {"口あ": 0.85, "口い": 0.0, "口う": 0.0} か None
    止めた()                                 # 鳴り終わった・割り込まれた

合成と再生の間には間が在る（合成 → 端末へ渡す → 鳴り出す）ので、預かるのと時計を始めるのを分けてある。

自律エージェント「フィオ」のアバターで使っている部品を、そのまま切り出した物です。
"""
from __future__ import annotations

import logging
import threading
import time

logger = logging.getLogger(__name__)

#: 口の三つ。アバターの表情の語彙と同じ名前（勝手な名前を作らない）
_口の形 = ("口あ", "口い", "口う")

#: 母音 → 口の形の濃さ。上の表のとおり。並びの無い音の時の開き方
#: （口あ 0.85 / 口い 0.55 / 口う 0.60）と大きさを揃えてある——同じ顔が二つの
#: 経路で違う開き方をすると、どちらが本当か判らなくなる。
_母音の口: dict[str, dict[str, float]] = {
    "a": {"口あ": 0.85, "口い": 0.00, "口う": 0.00},
    "i": {"口あ": 0.00, "口い": 0.55, "口う": 0.00},
    "u": {"口あ": 0.00, "口い": 0.00, "口う": 0.60},
    "e": {"口あ": 0.20, "口い": 0.45, "口う": 0.00},
    "o": {"口あ": 0.25, "口い": 0.00, "口う": 0.50},
    "N": {"口あ": 0.00, "口い": 0.00, "口う": 0.15},
}
_閉じた口: dict[str, float] = {名: 0.0 for 名 in _口の形}


def 並べる(query: dict) -> list[dict]:
    """VOICEVOX の `audio_query` → `[{"t": 開始秒, "秒": 長さ, "母音": "a"}, …]`。

    `t` は**鳴り始めからの秒**。`speedScale` で割るのは、話速を変えると音素長も
    そのぶん縮むため（読まないと、速く喋らせた日に口だけ遅れる）。

    読めない形が来たら空の並びを返す（**推測で埋めない**）。呼び側は空＝退路へ倒す。
    """
    try:
        速さ = float(query.get("speedScale") or 1.0) or 1.0
        位置 = float(query.get("prePhonemeLength") or 0.0)
        並び: list[dict] = []
        for 句 in query.get("accent_phrases") or []:
            for モーラ in 句.get("moras") or []:
                子音 = float(モーラ.get("consonant_length") or 0.0)
                母音長 = float(モーラ.get("vowel_length") or 0.0)
                # 口が形になるのは母音の間。子音は渡りとして送る。
                並び.append({"t": (位置 + 子音) / 速さ,
                             "秒": 母音長 / 速さ,
                             "母音": str(モーラ.get("vowel") or "")})
                位置 += 子音 + 母音長
            間 = 句.get("pause_mora")
            if 間:
                # 間は口を閉じる。並びへは入れず、時計だけ進める。
                位置 += float(間.get("vowel_length") or 0.0)
        return 並び
    except Exception as e:
        logger.debug("[口の動き] audio_query を並べられない: %s", e, exc_info=True)
        return []


def 口の形(母音: str) -> dict[str, float]:
    """母音一つ → 三つの形の濃さ。**知らない母音は閉じた口**（嘘の形を作らない）。"""
    形 = _母音の口.get(母音)
    return dict(形) if 形 else dict(_閉じた口)


# ── いま鳴っている並び（プロセス内に一つ）──────────────────────────
_錠 = threading.Lock()
_預かり: list[dict] | None = None     # 合成できたが、まだ鳴り始めていない並び
_並び: list[dict] | None = None       # いま鳴っている並び
_始まり: float = 0.0                  # それが鳴り始めた時刻（time.time()）
_終わり: float = 0.0                  # 鳴り終わる見込みの時刻


def 次に鳴る(並び: list[dict] | None) -> None:
    """合成できた並びを預かる。**まだ口は動かない**（鳴り始めていないから）。"""
    global _預かり
    with _錠:
        _預かり = list(並び) if 並び else None


def 鳴らし始めた(いま: float | None = None) -> bool:
    """預かっている並びを「今から鳴る」ものにする。預かりが無ければ False。

    ⚠ 預かりは**一回で使い切る**。使い回すと、合成を経ていない音（外から来た WAV）で
      前の文の口が鳴り出す。
    """
    global _預かり, _並び, _始まり, _終わり
    with _錠:
        if not _預かり:
            return False
        _並び, _預かり = _預かり, None
        _始まり = float(いま if いま is not None else time.time())
        最後 = _並び[-1]
        _終わり = _始まり + float(最後["t"]) + float(最後["秒"])
        return True


def 止めた() -> None:
    """鳴り終わった／割り込まれた。**口を閉じる。**"""
    global _並び, _始まり, _終わり
    with _錠:
        _並び, _始まり, _終わり = None, 0.0, 0.0


def 鳴っているか(いま: float | None = None) -> bool:
    with _錠:
        if not _並び:
            return False
        return float(いま if いま is not None else time.time()) <= _終わり


def いまの口(いま: float | None = None) -> dict[str, float] | None:
    """**その瞬間の口の形。**鳴っていなければ `None`（呼び側が退路を選べる）。

    並びは時刻順なので、経過秒を跨いだモーラを一つ引くだけ。モーラの隙間
    （子音の渡り）は**その次のモーラの形へ寄せる**——ここを閉じた口にすると、
    子音のたびに口が閉じて**震えて見える**。
    """
    with _錠:
        並び, 始まり, 終わり = _並び, _始まり, _終わり
    if not 並び:
        return None
    t = float(いま if いま is not None else time.time()) - 始まり
    if t < 0 or (始まり + t) > 終わり:
        return None
    for 点 in 並び:
        if t < 点["t"]:
            # まだこのモーラの子音の途中＝次に来る形へ寄せる（渡り）
            return 口の形(点["母音"])
        if t <= 点["t"] + 点["秒"]:
            return 口の形(点["母音"])
    return dict(_閉じた口)


# English names
align = 並べる
mouth_shape = 口の形
queue_next = 次に鳴る
started = 鳴らし始めた
stopped = 止めた
is_speaking = 鳴っているか
mouth_now = いまの口
