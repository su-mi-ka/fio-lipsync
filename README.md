# fio-lipsync

VOICEVOX の `/audio_query` が返す**モーラごとの音素の長さ**から、喋っているその瞬間の
アバターの口の形を出します。どの母音が・いつ・何秒鳴るかは、鳴らす前から合成器が知っているので、
口を推測で開け閉めしません。

Lip-sync for an avatar from VOICEVOX's `/audio_query`: the synthesizer already knows which vowel sounds,
when, and for how long — so the mouth follows the speech instead of guessing.

自律エージェント「フィオ」のアバターで使っている部品を、そのまま切り出した物です。

## 使い方

```python
import json, urllib.parse, urllib.request
import voicevox_lipsync as 口

q = json.load(urllib.request.urlopen(urllib.request.Request(
    "http://127.0.0.1:50021/audio_query?speaker=1&text=" + urllib.parse.quote("やっほー"), method="POST")))

口.次に鳴る(口.並べる(q))     # 合成した時に預ける（まだ口は動かない）
口.鳴らし始めた()             # 音が鳴り出した瞬間に時計を始める
口.いまの口()                 # 描くたびに → {"口あ": 0.85, "口い": 0.0, "口う": 0.0}、鳴っていなければ None
口.止めた()                   # 鳴り終わった・割り込まれた
```

English names: `align`, `queue_next`, `started`, `mouth_now`, `stopped`, `is_speaking`, `mouth_shape`.

| 母音 | 口あ | 口い | 口う |
|---|---|---|---|
| a | 0.85 | 0 | 0 |
| i | 0 | 0.55 | 0 |
| u | 0 | 0 | 0.60 |
| e | 0.20 | 0.45 | 0 |
| o | 0.25 | 0 | 0.50 |
| N（ん） | 0 | 0 | 0.15 |
| cl（っ）・pau（間）・知らない母音 | 0 | 0 | 0 |

- `speedScale` で割るので、話速を変えても口が遅れません。
- 子音の途中は**次の母音の形**へ寄せます（子音のたびに閉じると、口が震えて見えるため）。
- 選ばなかった形は 0 を明示して返します（前の形が残って半開きで固まらないように）。
- 合成と再生の間には間があるので、並びを預かる `次に鳴る()` と時計を始める `鳴らし始めた()` を分けてあります。
  預かりは一回で使い切ります（合成を経ていない音で前の文の口が動かないように）。
- 並びの無い音（外から来た WAV など）では `いまの口()` が `None` を返すので、呼び側で別の手当てを選んでください。

## テスト

```
pip install -e .[dev]
pytest
```

依存はありません（標準ライブラリだけ）。VOICEVOX は使う側で動かしてください。
VOICEVOX の音声を公開する時は、各キャラクターの利用規約（クレジット表記など）に従ってください。

## License

MIT
