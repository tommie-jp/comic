"""コミックの縮小版と一覧ページ (index.html)、README の一覧を作る。

置き方:
    comic-NN/series.json          {"label_ja": "学習コミック", "label_en": "Learning Comic"}
    comic-NN/NNN/meta.json        題・ライセンス・出典 (README.md を参照)
    comic-NN/NNN/pPP_ja.png       PP ページ目の日本語版 (.png / .jpg / .jpeg)
    comic-NN/NNN/pPP_en.png       PP ページ目の英語版

実行 (リポジトリの直下で):
    uv run --with pillow python tools/build_site.py           # 作る
    uv run --with pillow python tools/build_site.py --check   # 古くないか確かめるだけ (書かない)

縮小版は毎回作り直して中身を比べ、違うときだけ書く (mtime は見ない)。
"""

from __future__ import annotations

import argparse
import html
import io
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, UnidentifiedImageError

THUMB_WIDTH = 480
THUMB_QUALITY = 80
THUMB_SUFFIX = "-thumb.webp"
PAGE_RE = re.compile(r"^p(\d{2})_(ja|en)\.(png|jpg|jpeg)$")
SERIES_RE = re.compile(r"^comic-\d{2}$")
COMIC_RE = re.compile(r"^\d{3}$")
LANGS = ("ja", "en")
LANG_LABEL = {"ja": "日本語", "en": "English"}
LANG_ALT = {"ja": "日本語版", "en": "English"}
LICENSES = {
    "CC BY-NC 4.0": "https://creativecommons.org/licenses/by-nc/4.0/deed.ja",
    "CC BY-SA 4.0": "https://creativecommons.org/licenses/by-sa/4.0/deed.ja",
    "CC BY 4.0": "https://creativecommons.org/licenses/by/4.0/deed.ja",
}
CREDIT_KEYS = ("where", "title", "author", "source", "url", "license")
README_START = "<!-- comics:start (tools/build_site.py が書く。手で直さない) -->"
README_END = "<!-- comics:end -->"
TEMPLATE_PATH = Path(__file__).with_name("index_template.html")
TEMPLATE_SLOT = "{{sections}}"
URL_RE = re.compile(r"^https?://\S+$")
MD_SPECIAL_RE = re.compile(r"([\\`*_\[\]|<>])")


class SiteError(Exception):
    """置き方の誤り。メッセージはそのまま利用者に見せる。"""


@dataclass(frozen=True)
class Page:
    number: int
    lang: str
    path: Path


@dataclass(frozen=True)
class Credit:
    where: str
    title: str
    author: str
    source: str
    url: str
    license: str


@dataclass(frozen=True)
class Comic:
    series: str
    no: str
    label_ja: str
    label_en: str
    title_ja: str
    title_en: str
    license: str
    credits: tuple[Credit, ...]
    pages: tuple[Page, ...]

    def languages(self) -> tuple[str, ...]:
        return tuple(lang for lang in LANGS if self.pages_of(lang))

    def pages_of(self, lang: str) -> tuple[Page, ...]:
        return tuple(sorted((p for p in self.pages if p.lang == lang), key=lambda p: p.number))

    @property
    def is_multi_page(self) -> bool:
        return any(len(self.pages_of(lang)) > 1 for lang in LANGS)


# ---- ファイル名 ----


def parse_page_name(name: str) -> tuple[int, str] | None:
    """'p01_ja.png' -> (1, 'ja')。決まりに合わない名前なら None。"""
    m = PAGE_RE.match(name)
    if not m or int(m.group(1)) == 0:
        return None
    return int(m.group(1)), m.group(2)


def thumb_path(src: Path) -> Path:
    return src.with_name(src.stem + THUMB_SUFFIX)


# ---- 読み込み ----


def read_json(path: Path) -> dict:
    if not path.is_file():
        raise SiteError(f"{path} がありません")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except UnicodeDecodeError as e:
        raise SiteError(f"{path} を UTF-8 で保存してください") from e
    except json.JSONDecodeError as e:
        raise SiteError(f"{path} が JSON として読めません: {e}") from e
    if not isinstance(data, dict):
        raise SiteError(f"{path} は {{...}} の形で書いてください")
    return data


def require_str(data: dict, key: str, where: Path) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise SiteError(f"{where} に {key} (文字列) がありません")
    return value


def require_license(name: str, where: Path) -> str:
    if name not in LICENSES:
        raise SiteError(f"{where} の license '{name}' は使えません (使える物: {', '.join(LICENSES)})")
    return name


def load_credits(meta: dict, where: Path) -> tuple[Credit, ...]:
    raw = meta.get("credits", [])
    if not isinstance(raw, list) or not all(isinstance(c, dict) for c in raw):
        raise SiteError(f"{where} の credits は {{...}} のリストで書いてください")
    credits = tuple(Credit(**{k: require_str(c, k, where) for k in CREDIT_KEYS}) for c in raw)
    for c in credits:
        require_license(c.license, where)
        if not URL_RE.match(c.url):
            raise SiteError(f"{where} の credits の url '{c.url}' は http:// か https:// で書いてください")
    return credits


def load_pages(comic_dir: Path) -> tuple[Page, ...]:
    pages = []
    for f in sorted(comic_dir.iterdir()):
        if f.name == "meta.json" or f.name.endswith(THUMB_SUFFIX) or f.name.startswith("."):
            continue
        parsed = parse_page_name(f.name)
        if parsed is None:
            raise SiteError(f"{f} の名前が決まり (pPP_ja / pPP_en、.png .jpg .jpeg) に合いません")
        pages.append(Page(parsed[0], parsed[1], f))
    if not pages:
        raise SiteError(f"{comic_dir} に画像がありません")
    keys = [f"p{p.number:02d}_{p.lang}" for p in pages]
    duplicates = sorted({k for k in keys if keys.count(k) > 1})
    if duplicates:
        raise SiteError(f"{comic_dir} の {', '.join(duplicates)} が重複しています (拡張子だけ違う画像がある)")
    for lang in LANGS:
        numbers = sorted(p.number for p in pages if p.lang == lang)
        for expected, actual in zip(range(1, len(numbers) + 1), numbers, strict=True):
            if expected != actual:
                raise SiteError(f"{comic_dir} の {lang} は p{expected:02d} が抜けています")
    return tuple(pages)


def load_comic(comic_dir: Path, series: dict) -> Comic:
    meta_path = comic_dir / "meta.json"
    meta = read_json(meta_path)
    return Comic(
        series=comic_dir.parent.name,
        no=comic_dir.name,
        label_ja=series["label_ja"],
        label_en=series["label_en"],
        title_ja=require_str(meta, "title_ja", meta_path),
        title_en=require_str(meta, "title_en", meta_path),
        license=require_license(require_str(meta, "license", meta_path), meta_path),
        credits=load_credits(meta, meta_path),
        pages=load_pages(comic_dir),
    )


def load_series(series_dir: Path) -> list[Comic]:
    path = series_dir / "series.json"
    raw = read_json(path)
    series = {k: require_str(raw, k, path) for k in ("label_ja", "label_en")}
    dirs = [d for d in series_dir.iterdir() if d.is_dir() and not d.name.startswith(".")]
    misnamed = [d.name for d in dirs if not COMIC_RE.match(d.name)]
    if misnamed:
        raise SiteError(f"{series_dir} の {', '.join(sorted(misnamed))} は 3 桁の番号 (NNN) にしてください")
    return [load_comic(d, series) for d in dirs]


def load_site(root: Path) -> list[Comic]:
    """全シリーズの回を、シリーズ順・新しい回が先の順で返す。"""
    series_dirs = sorted(d for d in root.iterdir() if d.is_dir() and SERIES_RE.match(d.name))
    comics = [c for d in series_dirs for c in load_series(d)]
    return sorted(comics, key=lambda c: (c.series, -int(c.no)))


# ---- 縮小版 ----


def render_thumbnail(src: Path) -> tuple[bytes, tuple[int, int]]:
    """幅 THUMB_WIDTH 以下の WebP を作り、その中身と大きさを返す。透過は白で埋め、小さい絵は広げない。"""
    try:
        with Image.open(src) as im:
            rgba = im.convert("RGBA")
    except (UnidentifiedImageError, OSError) as e:
        raise SiteError(f"{src} が画像として読めません: {e}") from e
    flat = Image.alpha_composite(Image.new("RGBA", rgba.size, "white"), rgba).convert("RGB")
    width = min(THUMB_WIDTH, flat.width)
    height = round(flat.height * width / flat.width)
    thumb = flat.resize((width, height), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    thumb.save(buf, "WEBP", quality=THUMB_QUALITY)
    return buf.getvalue(), thumb.size


# ---- index.html ----


def esc(text: str) -> str:
    return html.escape(text, quote=True)


def rel(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def render_figure(comic: Comic, page: Page, size: tuple[int, int], root: Path) -> str:
    label_alt = comic.label_ja if page.lang == "ja" else comic.label_en
    title = comic.title_ja if page.lang == "ja" else comic.title_en
    page_note = f" p{page.number}" if comic.is_multi_page else ""
    alt = f"{label_alt} No.{comic.no} {title} ({LANG_ALT[page.lang]}{page_note})"
    caption = f"{LANG_LABEL[page.lang]}{page_note}"
    return (
        "      <figure>\n"
        f'        <a href="{esc(rel(page.path, root))}"><img src="{esc(rel(thumb_path(page.path), root))}"'
        f' width="{size[0]}" height="{size[1]}" loading="lazy" alt="{esc(alt)}"></a>\n'
        f"        <figcaption>{esc(caption)}</figcaption>\n"
        "      </figure>\n"
    )


def render_credit_html(credit: Credit) -> str:
    return (
        f'{esc(credit.where)}: “<a href="{esc(credit.url)}">{esc(credit.title)}</a>”'
        f" by {esc(credit.author)}, {esc(credit.source)},"
        f' <a href="{esc(LICENSES[credit.license])}">{esc(credit.license)}</a>。'
    )


def render_section(comic: Comic, sizes: dict[Path, tuple[int, int]], root: Path) -> str:
    figures = "".join(
        render_figure(comic, page, sizes[page.path], root)
        for lang in comic.languages()
        for page in comic.pages_of(lang)
    )
    notes = [render_credit_html(c) for c in comic.credits]
    notes.append(f'ライセンス: <a href="{esc(LICENSES[comic.license])}">{esc(comic.license)}</a>')
    note_html = "<br>\n      ".join(notes)
    return (
        f'  <section id="{esc(comic.series)}-{esc(comic.no)}">\n'
        f'    <p class="no">{esc(comic.label_ja)} No.{esc(comic.no)}</p>\n'
        f"    <h2>{esc(comic.title_ja)}</h2>\n"
        f'    <p class="en-title">{esc(comic.title_en)}</p>\n'
        f'    <div class="pages">\n{figures}    </div>\n'
        f'    <p class="credit">\n      {note_html}\n    </p>\n'
        "  </section>\n"
    )


def render_index(comics: list[Comic], sizes: dict[Path, tuple[int, int]], root: Path) -> str:
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    if TEMPLATE_SLOT not in template:
        raise SiteError(f"{TEMPLATE_PATH} に {TEMPLATE_SLOT} がありません")
    sections = "\n".join(render_section(c, sizes, root) for c in comics)
    return template.replace(TEMPLATE_SLOT, sections.rstrip("\n"))


# ---- README.md ----


def md_text(text: str) -> str:
    """Markdown の文中・表の中で、記号として読まれる文字を逃がし、改行は空白にする。"""
    return MD_SPECIAL_RE.sub(r"\\\1", " ".join(text.split()))


def md_link(text: str, url: str) -> str:
    return f"[{md_text(text)}](<{url}>)"


def render_readme_block(comics: list[Comic], root: Path) -> str:
    rows = ["| No. | 題 | 日本語 | English | ライセンス |", "| --- | --- | --- | --- | --- |"]
    for c in comics:
        links = {
            lang: " ".join(f"[p{p.number:02d}]({rel(p.path, root)})" for p in c.pages_of(lang)) or "-"
            for lang in LANGS
        }
        rows.append(
            f"| {c.no} | {md_text(c.title_ja)} | {links['ja']} | {links['en']}"
            f" | {md_link(c.license, LICENSES[c.license])} |"
        )
    credit_lines = [
        f'- No.{c.no} {md_text(cr.where)}: "{md_link(cr.title, cr.url)}" by {md_text(cr.author)},'
        f" {md_text(cr.source)}, {md_link(cr.license, LICENSES[cr.license])}"
        for c in comics
        for cr in c.credits
    ]
    parts = ["\n".join(rows)]
    if credit_lines:
        parts.append("出典:\n\n" + "\n".join(credit_lines))
    return "\n\n".join(parts)


def replace_readme_block(readme: str, block: str) -> str:
    start = readme.find(README_START)
    end = readme.find(README_END, start) if start >= 0 else -1
    if end < 0:
        raise SiteError(f"README.md に目印 '{README_START}' と '{README_END}' がありません")
    return readme[: start + len(README_START)] + "\n\n" + block + "\n\n" + readme[end:]


# ---- 実行 ----


def collect_outputs(comics: list[Comic], root: Path) -> tuple[dict[Path, bytes], dict[Path, tuple[int, int]]]:
    """作るべきファイルの中身 (縮小版・index.html・README.md) と、縮小版の大きさを返す。"""
    outputs: dict[Path, bytes] = {}
    sizes: dict[Path, tuple[int, int]] = {}
    for page in (p for c in comics for p in c.pages):
        data, sizes[page.path] = render_thumbnail(page.path)
        outputs[thumb_path(page.path)] = data
    readme_path = root / "README.md"
    if not readme_path.is_file():
        raise SiteError(f"{readme_path} がありません")
    readme = replace_readme_block(readme_path.read_text(encoding="utf-8"), render_readme_block(comics, root))
    outputs[root / "index.html"] = render_index(comics, sizes, root).encode("utf-8")
    outputs[readme_path] = readme.encode("utf-8")
    return outputs, sizes


def build(root: Path, check: bool) -> list[str]:
    """出力を作る。中身が変わる物だけ書き、その名前を返す (check のときは書かない)。"""
    outputs, _ = collect_outputs(load_site(root), root)
    changed = [path for path, data in outputs.items() if not path.exists() or path.read_bytes() != data]
    if not check:
        for path in changed:
            path.write_bytes(outputs[path])
    return [str(p) for p in changed]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="縮小版と一覧ページ・README の一覧を作る")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--check", action="store_true", help="書かずに、古い出力があれば 1 で終わる")
    args = parser.parse_args(argv)
    try:
        stale = build(args.root.resolve(), args.check)
    except SiteError as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 1
    if args.check and stale:
        print("古い出力があります。build_site.py を走らせてください:", file=sys.stderr)
        print("\n".join(f"  {s}" for s in stale), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
