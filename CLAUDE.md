# CLAUDE.md

AI を使って作るコミックの公開リポジトリ。

**公開リポジトリ**。機密情報・他の private プロジェクトの名前・個人的な判断の経緯は書かない
(それらは親の非公開ワークスペースに置く)。

## このリポジトリの構成

- [README.md](README.md) — 概要と一覧
- [index.html](index.html) — GitHub Pages の一覧ページ (`main` の直下から公開。`.nojekyll` で Jekyll を止める)
- [tools/build_site.py](tools/build_site.py) — 縮小版・`index.html`・README の一覧を `meta.json` から作る (`index.html` と README の一覧は手で直さない。使い方は README)
- `go/` — コミックの QR コードから来る転送ページ。QR コードは印刷すると直せないので、行き先の資料の URL が変わったらここだけを直す (`go/rup-min.html` → RUP 最小実装ガイド)。`tools/build_site.py` は読まない
- `comic-01/NNN/` — 学習コミック No.NNN。`pNN_ja` / `pNN_en` が NN ページ目の原寸 (ページは 2 桁、1 枚の回は `p01` だけ)、`*-thumb.webp` が一覧用の縮小版 (幅 480px)

## 運用ルール

1. **マージは fast-forward のみ**: 作業ブランチを切ってコミットし、`git merge --ff-only` で main に取り込む
2. **コミットは conventional commits 形式** (`feat:` / `fix:` / `docs:` / `chore:` など)
3. **Markdown は lint を通す**: `npx markdownlint-cli '**/*.md' --ignore node_modules`
