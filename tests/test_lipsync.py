# -*- coding: utf-8 -*-
import pytest

import voicevox_lipsync as 口


def モーラ(母音, 子音=None, 長さ=0.1):
    return {"vowel": 母音, "consonant_length": 子音, "vowel_length": 長さ}


#: 2026-09-01 に実測した "やっほー、" の頭（README と docstring の表と同じ値）
実測 = {
    "speedScale": 1.0, "prePhonemeLength": 0.1,
    "accent_phrases": [
        {"moras": [モーラ("a", 0.0938, 0.1502), モーラ("cl", None, 0.0790), モーラ("o", 0.0978, 0.1108), モーラ("o", None, 0.1736)],
         "pause_mora": {"vowel": "pau", "vowel_length": 0.3191}},
        {"moras": [モーラ("i", 0.05, 0.12)], "pause_mora": None},
    ],
}


@pytest.fixture(autouse=True)
def _閉じてから始める():
    口.止めた()
    口.次に鳴る(None)
    yield
    口.止めた()


def test_並べるは母音の鳴り始めと長さを鳴り始めからの秒で返す():
    並び = 口.並べる(実測)
    assert [p["母音"] for p in 並び] == ["a", "cl", "o", "o", "i"]
    assert 並び[0]["t"] == pytest.approx(0.1 + 0.0938)
    assert 並び[0]["秒"] == pytest.approx(0.1502)
    # 間（pause_mora）は並びに入れず、時計だけ進める
    前の終わり = 0.1 + 0.0938 + 0.1502 + 0.0790 + 0.0978 + 0.1108 + 0.1736
    assert 並び[4]["t"] == pytest.approx(前の終わり + 0.3191 + 0.05)


def test_話速を上げると並びも縮む():
    速い = dict(実測, speedScale=2.0)
    for 普通, 速 in zip(口.並べる(実測), 口.並べる(速い)):
        assert 速["t"] == pytest.approx(普通["t"] / 2)
        assert 速["秒"] == pytest.approx(普通["秒"] / 2)


def test_読めない形は空の並び():
    assert 口.並べる({"accent_phrases": [{"moras": [{"vowel_length": "x"}]}]}) == []
    assert 口.並べる({}) == []


def test_口の形は三つとも値を持ち_知らない母音は閉じた口():
    for 母音 in ("a", "i", "u", "e", "o", "N", "cl", "pau", "?"):
        形 = 口.口の形(母音)
        assert set(形) == {"口あ", "口い", "口う"}
    assert 口.口の形("a")["口あ"] > 0.5
    assert 口.口の形("cl") == {"口あ": 0.0, "口い": 0.0, "口う": 0.0}
    形 = 口.口の形("a"); 形["口あ"] = 9
    assert 口.口の形("a")["口あ"] != 9, "返した辞書を書き換えても表は変わらない"


def test_預けただけでは口は動かず_鳴らし始めてから時刻の形を返す():
    並び = 口.並べる(実測)
    口.次に鳴る(並び)
    assert 口.いまの口(100.0) is None
    assert 口.鳴らし始めた(100.0) is True
    assert 口.いまの口(99.9) is None                        # 鳴り始める前
    assert 口.いまの口(100.0 + 並び[0]["t"] + 0.01) == 口.口の形("a")
    assert 口.いまの口(100.0 + 並び[1]["t"] + 0.01) == 口.口の形("cl")
    assert 口.鳴っているか(100.0 + 0.2)
    最後 = 並び[-1]
    assert 口.いまの口(100.0 + 最後["t"] + 最後["秒"] + 0.01) is None   # 鳴り終わった
    assert not 口.鳴っているか(100.0 + 最後["t"] + 最後["秒"] + 0.01)


def test_子音の渡りは次の母音の形へ寄せる():
    並び = 口.並べる(実測)
    口.次に鳴る(並び); 口.鳴らし始めた(0.0)
    渡り = 並び[2]["t"] - 0.01                               # ホ の子音の途中
    assert 口.いまの口(渡り) == 口.口の形("o")


def test_預かりは一回で使い切る():
    口.次に鳴る(口.並べる(実測))
    assert 口.鳴らし始めた(0.0) is True
    口.止めた()
    assert 口.鳴らし始めた(10.0) is False, "前の文の並びで次の音の口が動かない"
    assert 口.いまの口(10.05) is None


def test_止めたら口を閉じる():
    口.次に鳴る(口.並べる(実測)); 口.鳴らし始めた(0.0)
    口.止めた()
    assert 口.いまの口(0.2) is None and not 口.鳴っているか(0.2)


def test_英語の名前も同じ物():
    assert 口.align is 口.並べる and 口.mouth_now is 口.いまの口 and 口.mouth_shape is 口.口の形
