"""build_site.py のテスト。実行: uv run --with pytest --with pillow pytest tools"""

import json
from pathlib import Path

import pytest
from PIL import Image

import build_site as bs

SERIES = {"label_ja": "学習コミック", "label_en": "Learning Comic"}
META = {"title_ja": "テストの回", "title_en": "Test Episode", "license": "CC BY-NC 4.0"}


def make_image(path: Path, size=(1024, 1536)) -> None:
    Image.new("RGB", size, "white").save(path)


def make_comic(root: Path, no: str, pages: list[str], meta: dict | None = None) -> Path:
    series_dir = root / "comic-01"
    series_dir.mkdir(exist_ok=True)
    (series_dir / "series.json").write_text(json.dumps(SERIES), encoding="utf-8")
    comic_dir = series_dir / no
    comic_dir.mkdir()
    (comic_dir / "meta.json").write_text(json.dumps(meta or META), encoding="utf-8")
    for name in pages:
        make_image(comic_dir / name)
    return comic_dir


def write_readme(root: Path) -> None:
    (root / "README.md").write_text(
        f"# comic\n\n{bs.README_START}\nold\n{bs.README_END}\n\n## 後ろ\n", encoding="utf-8"
    )


# ---- ファイル名 ----


@pytest.mark.parametrize(
    "name, expected",
    [
        ("p01_ja.png", (1, "ja")),
        ("p12_en.jpg", (12, "en")),
        ("p03_ja.jpeg", (3, "ja")),
    ],
)
def test_parse_page_name_accepts_two_digit_page_and_known_language(name, expected):
    assert bs.parse_page_name(name) == expected


@pytest.mark.parametrize(
    "name", ["p1_ja.png", "p001_ja.png", "p01_fr.png", "ja.png", "p01_ja.gif", "p00_ja.png"]
)
def test_parse_page_name_rejects_other_names(name):
    assert bs.parse_page_name(name) is None


def test_thumb_name_appends_suffix_and_uses_webp():
    assert bs.thumb_path(Path("a/p02_en.jpg")) == Path("a/p02_en-thumb.webp")


# ---- 読み込み ----


def test_load_site_sorts_newest_first_and_groups_pages_by_language(tmp_path):
    make_comic(tmp_path, "001", ["p01_ja.jpg", "p01_en.jpg"])
    make_comic(tmp_path, "002", ["p02_ja.png", "p01_ja.png", "p01_en.png"])

    comics = bs.load_site(tmp_path)

    assert [c.no for c in comics] == ["002", "001"]
    assert [p.path.name for p in comics[0].pages_of("ja")] == ["p01_ja.png", "p02_ja.png"]
    assert comics[0].languages() == ("ja", "en")


def test_load_site_fails_when_meta_json_is_missing(tmp_path):
    comic_dir = make_comic(tmp_path, "001", ["p01_ja.png"])
    (comic_dir / "meta.json").unlink()

    with pytest.raises(bs.SiteError, match="meta.json"):
        bs.load_site(tmp_path)


def test_load_site_fails_on_unknown_license(tmp_path):
    make_comic(tmp_path, "001", ["p01_ja.png"], {**META, "license": "MIT"})

    with pytest.raises(bs.SiteError, match="license"):
        bs.load_site(tmp_path)


def test_load_site_fails_on_misnamed_image(tmp_path):
    make_comic(tmp_path, "001", ["p01_ja.png", "p2_ja.png"])

    with pytest.raises(bs.SiteError, match="p2_ja.png"):
        bs.load_site(tmp_path)


def test_load_site_fails_when_pages_skip_a_number(tmp_path):
    make_comic(tmp_path, "001", ["p01_ja.png", "p03_ja.png"])

    with pytest.raises(bs.SiteError, match="p02"):
        bs.load_site(tmp_path)


def test_load_site_fails_when_comic_has_no_pages(tmp_path):
    make_comic(tmp_path, "001", [])

    with pytest.raises(bs.SiteError, match="画像"):
        bs.load_site(tmp_path)


def test_load_site_ignores_existing_thumbnails(tmp_path):
    comic_dir = make_comic(tmp_path, "001", ["p01_ja.png"])
    make_image(comic_dir / "p01_ja-thumb.webp", (480, 720))

    comics = bs.load_site(tmp_path)

    assert len(comics[0].pages) == 1


# ---- 縮小版 ----


def test_render_thumbnail_limits_width_and_keeps_aspect(tmp_path):
    src = tmp_path / "p01_ja.png"
    make_image(src)

    data, size = bs.render_thumbnail(src)

    assert size == (480, 720)
    assert data[:4] == b"RIFF"


def test_render_thumbnail_does_not_enlarge_small_image(tmp_path):
    src = tmp_path / "p01_ja.png"
    make_image(src, (300, 450))

    _, size = bs.render_thumbnail(src)

    assert size == (300, 450)


def test_render_thumbnail_puts_transparent_image_on_white(tmp_path):
    src = tmp_path / "p01_ja.png"
    Image.new("RGBA", (480, 720), (0, 0, 0, 0)).save(src)
    dst = tmp_path / "out.webp"

    data, _ = bs.render_thumbnail(src)
    dst.write_bytes(data)

    with Image.open(dst) as im:
        assert im.convert("RGB").getpixel((10, 10)) == (255, 255, 255)


def test_render_thumbnail_reports_broken_image(tmp_path):
    src = tmp_path / "p01_ja.png"
    src.write_bytes(b"not an image")

    with pytest.raises(bs.SiteError, match="p01_ja.png"):
        bs.render_thumbnail(src)


# ---- 出力 ----


def test_build_writes_index_and_readme_block(tmp_path):
    make_comic(tmp_path, "001", ["p01_ja.png", "p01_en.png"])
    write_readme(tmp_path)

    assert bs.main(["--root", str(tmp_path)]) == 0

    index = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert 'href="comic-01/001/p01_ja.png"' in index
    assert 'src="comic-01/001/p01_en-thumb.webp" width="480" height="720"' in index
    assert "学習コミック No.001" in index
    readme = (tmp_path / "README.md").read_text(encoding="utf-8")
    assert "old" not in readme
    assert "[p01](comic-01/001/p01_ja.png)" in readme
    assert readme.endswith("## 後ろ\n")


def test_multi_page_comic_labels_each_page(tmp_path):
    make_comic(tmp_path, "004", ["p01_ja.png", "p02_ja.png"])
    write_readme(tmp_path)

    bs.main(["--root", str(tmp_path)])

    index = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert "日本語 p1" in index and "日本語 p2" in index


def test_credits_are_escaped_and_linked(tmp_path):
    credit = {
        "where": "⑥ の写真",
        "title": "A <Box>",
        "author": "X & Y",
        "source": "Wikimedia Commons",
        "url": "https://example.org/box",
        "license": "CC BY-SA 4.0",
    }
    make_comic(tmp_path, "003", ["p01_ja.png"], {**META, "credits": [credit]})
    write_readme(tmp_path)

    bs.main(["--root", str(tmp_path)])

    index = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert "A &lt;Box&gt;" in index and "X &amp; Y" in index
    assert 'href="https://example.org/box"' in index


def test_check_mode_reports_stale_output_without_writing(tmp_path):
    make_comic(tmp_path, "001", ["p01_ja.png"])
    write_readme(tmp_path)
    bs.main(["--root", str(tmp_path)])
    assert bs.main(["--root", str(tmp_path), "--check"]) == 0

    make_comic(tmp_path, "002", ["p01_ja.png"])

    assert bs.main(["--root", str(tmp_path), "--check"]) == 1
    assert not (tmp_path / "comic-01/002/p01_ja-thumb.webp").exists()


def test_main_returns_error_when_readme_markers_are_missing(tmp_path, capsys):
    make_comic(tmp_path, "001", ["p01_ja.png"])
    (tmp_path / "README.md").write_text("# comic\n", encoding="utf-8")

    assert bs.main(["--root", str(tmp_path)]) == 1
    assert "README" in capsys.readouterr().err


def test_check_mode_detects_thumbnail_of_replaced_image(tmp_path):
    comic_dir = make_comic(tmp_path, "001", ["p01_ja.png"])
    write_readme(tmp_path)
    bs.main(["--root", str(tmp_path)])

    Image.new("RGB", (1024, 1536), "black").save(comic_dir / "p01_ja.png")

    assert bs.main(["--root", str(tmp_path), "--check"]) == 1
    assert bs.main(["--root", str(tmp_path)]) == 0
    assert bs.main(["--root", str(tmp_path), "--check"]) == 0


def test_build_does_not_rewrite_unchanged_thumbnail(tmp_path):
    comic_dir = make_comic(tmp_path, "001", ["p01_ja.png"])
    write_readme(tmp_path)
    bs.main(["--root", str(tmp_path)])
    before = (comic_dir / "p01_ja-thumb.webp").stat().st_mtime_ns

    bs.main(["--root", str(tmp_path)])

    assert (comic_dir / "p01_ja-thumb.webp").stat().st_mtime_ns == before


def test_load_site_reports_duplicate_page(tmp_path):
    make_comic(tmp_path, "001", ["p01_ja.png", "p01_ja.jpg"])

    with pytest.raises(bs.SiteError, match="p01_ja が重複"):
        bs.load_site(tmp_path)


def test_load_site_fails_on_misnamed_comic_directory(tmp_path):
    make_comic(tmp_path, "001", ["p01_ja.png"])
    (tmp_path / "comic-01" / "0002").mkdir()

    with pytest.raises(bs.SiteError, match="0002"):
        bs.load_site(tmp_path)


def test_load_site_rejects_non_http_credit_url(tmp_path):
    credit = {
        "where": "写真",
        "title": "t",
        "author": "a",
        "source": "s",
        "url": "javascript:alert(1)",
        "license": "CC BY-SA 4.0",
    }
    make_comic(tmp_path, "001", ["p01_ja.png"], {**META, "credits": [credit]})

    with pytest.raises(bs.SiteError, match="url"):
        bs.load_site(tmp_path)


def test_load_site_reports_non_utf8_meta(tmp_path):
    comic_dir = make_comic(tmp_path, "001", ["p01_ja.png"])
    (comic_dir / "meta.json").write_bytes('{"title_ja": "日本"}'.encode("cp932"))

    with pytest.raises(bs.SiteError, match="meta.json"):
        bs.load_site(tmp_path)


def test_readme_escapes_markdown_in_titles_and_credits(tmp_path):
    credit = {
        "where": "写真",
        "title": "Box [v2]",
        "author": "A_B",
        "source": "s",
        "url": "https://example.org/a_(b)",
        "license": "CC BY-SA 4.0",
    }
    meta = {**META, "title_ja": "A|B\nC", "credits": [credit]}
    make_comic(tmp_path, "001", ["p01_ja.png"], meta)
    write_readme(tmp_path)

    bs.main(["--root", str(tmp_path)])

    readme = (tmp_path / "README.md").read_text(encoding="utf-8")
    assert "| A\\|B C |" in readme
    assert "[Box \\[v2\\]](<https://example.org/a_(b)>)" in readme
    assert "A\\_B" in readme


def test_readme_end_marker_is_searched_after_start_marker(tmp_path):
    make_comic(tmp_path, "001", ["p01_ja.png"])
    (tmp_path / "README.md").write_text(
        f"{bs.README_END}\n{bs.README_START}\nold\n{bs.README_END}\n", encoding="utf-8"
    )

    assert bs.main(["--root", str(tmp_path)]) == 0
    assert "old" not in (tmp_path / "README.md").read_text(encoding="utf-8")


def test_main_fails_when_template_has_no_placeholder(tmp_path, monkeypatch):
    make_comic(tmp_path, "001", ["p01_ja.png"])
    write_readme(tmp_path)
    template = tmp_path / "t.html"
    template.write_text("<main></main>", encoding="utf-8")
    monkeypatch.setattr(bs, "TEMPLATE_PATH", template)

    assert bs.main(["--root", str(tmp_path)]) == 1
