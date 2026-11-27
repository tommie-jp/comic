# comic

AI を使って作る学習コミックの公開リポジトリ。
一覧は GitHub Pages で見られる: <https://tommie-jp.github.io/comic/>

## 一覧

<!-- comics:start (tools/build_site.py が書く。手で直さない) -->

| No. | 題 | 日本語 | English | ライセンス |
| --- | --- | --- | --- | --- |
| 004 | コンピュータオセロの歴史：自作CPUで打つ前に知りたい「読み」と「評価」 | [p01](comic-01/004/p01_ja.png) | - | [CC BY-NC 4.0](<https://creativecommons.org/licenses/by-nc/4.0/deed.ja>) |
| 003 | APPLE創業前夜：DTMFとジョブズ＆ウォズ | [p01](comic-01/003/p01_ja.png) | [p01](comic-01/003/p01_en.png) | [CC BY-SA 4.0](<https://creativecommons.org/licenses/by-sa/4.0/deed.ja>) |
| 002 | NVIDIAの歴史 番外編：創業者と「議決権」のはなし | [p01](comic-01/002/p01_ja.png) | [p01](comic-01/002/p01_en.png) | [CC BY-NC 4.0](<https://creativecommons.org/licenses/by-nc/4.0/deed.ja>) |
| 001 | NVIDIAの歴史 | [p01](comic-01/001/p01_ja.jpg) | [p01](comic-01/001/p01_en.jpg) | [CC BY-NC 4.0](<https://creativecommons.org/licenses/by-nc/4.0/deed.ja>) |

出典:

- No.003 ⑥ の写真: "[Blue Box at the Powerhouse Museum](<https://commons.wikimedia.org/wiki/File:Blue_Box_at_the_Powerhouse_Museum.jpg>)" by Maksym Kozlenko, Wikimedia Commons, [CC BY-SA 4.0](<https://creativecommons.org/licenses/by-sa/4.0/deed.ja>)

<!-- comics:end -->

転載するときは「tommie.jp」と出典のページを書く。

## 新しい回の足し方

1. `comic-01/NNN/` を作り、画像を `pPP_ja.png` / `pPP_en.png` の名前で置く
   (`PP` は 2 桁のページ番号。1 枚の回は `p01` だけ。`.jpg` も可)
2. 同じ所に `meta.json` を書く

   ```json
   {
     "title_ja": "日本語の題",
     "title_en": "English title",
     "license": "CC BY-NC 4.0",
     "credits": [
       {
         "where": "⑥ の写真",
         "title": "作品名",
         "author": "作者",
         "source": "Wikimedia Commons",
         "url": "https://...",
         "license": "CC BY-SA 4.0"
       }
     ]
   }
   ```

   `credits` は他の人の素材を使ったときだけ書く。
   `license` に使える物は `tools/build_site.py` の `LICENSES` にある。
3. リポジトリの直下で、縮小版 (`*-thumb.webp`)・`index.html`・この README の一覧を作る

   ```bash
   uv run --with pillow python tools/build_site.py
   ```

4. コミットして push すると、1 分ほどで Pages に出る

作った物が古くないかは `--check` で確かめられる (書き換えはしない)。
縮小版は毎回作り直して中身を比べ、変わった物だけ書く。

## スクリプトのテスト

```bash
cd tools && uv run --with pytest --with pillow pytest
```
