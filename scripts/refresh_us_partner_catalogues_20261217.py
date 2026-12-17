"""Use the homepage's approved US partnership copy across B2B and print."""
from hashlib import sha256
from html import escape
import json
from math import ceil
import re
from shutil import copyfile

from lxml import html
import pymupdf as fitz

from refresh_catalogues import ROOT
import reflect_low_sodium as print_assets


LANGUAGES = ('ko', 'en', 'es', 'zh', 'ja', 'ar', 'fr', 'de', 'it')
PREVIOUS = '20261217-milestones'
RELEASE = '20261217-us-partners'
PAGE_INDEX = 6
CATALOGUES = ROOT / 'assets/catalogues'
KOREAN_TITLE = '서울쿡과 함께할 미국 유통 파트너를 찾습니다'


def homepage_copy():
    homepage = (ROOT / 'index.html').read_text()
    headings = list(re.finditer(r'      <h2>\n[\s\S]*?      </h2>', homepage))
    heading = next(h for h in headings if KOREAN_TITLE in h.group())
    body = re.match(r'\n      <p class="lead" style="margin-top:18px">\n[\s\S]*?      </p>', homepage[heading.end():])
    assert body is not None
    browser_markup = heading.group() + body.group()
    fragment = html.fragment_fromstring(browser_markup, create_parent=True)
    title_elements = fragment.xpath('./h2/span')
    body_elements = fragment.xpath('./p/span')
    assert tuple(span.get('lang') for span in title_elements) == LANGUAGES
    assert tuple(span.get('lang') for span in body_elements) == LANGUAGES
    copies = {
        title.get('lang'): (title.text_content(), paragraph.text_content())
        for title, paragraph in zip(title_elements, body_elements, strict=True)
    }
    return copies, browser_markup


def update_b2b(markup):
    path = ROOT / 'b2b/index.html'
    existing = path.read_text()
    if KOREAN_TITLE in existing:
        return
    old_heading = '        <h2><span data-ko>미국 시장, 이미 준비되어 있습니다</span>'
    marker = existing.index(old_heading)
    end = existing.index('</p>', marker) + len('</p>')
    replacement = '\n'.join('  ' + line for line in markup.splitlines())
    revised = existing[:marker] + replacement + existing[end:]
    revised = revised.replace(
        'FDA Nutrition Facts 패널 및 알러지 표기 영문 라벨 기본 제공',
        '영문 라벨 기본 제공 · 영양성분표(Nutrition Facts) 및 알레르기 유발물질 표기',
    )
    path.write_text(revised)


def panel_location(page, lang):
    paragraphs = [
        box[3] for box in page.get_text('blocks')
        if box[6] == 0 and 135 <= box[1] < 228
    ]
    if not paragraphs:
        raise ValueError(f'Introduction not found in {lang} company export page')
    return fitz.Rect(48, max(179, ceil(max(paragraphs)) + 5), 547, 274)


def export_panel(bounds, lang, title, paragraph):
    panel = fitz.open()
    page = panel.new_page(width=bounds.width, height=bounds.height)
    rtl = (lang == 'ar')
    page.draw_rect(page.rect, fill=(.954, .970, .957), color=None)
    edge = page.rect.width if rtl else 0
    page.draw_line((edge, 0), (edge, page.rect.height), color=(.15, .37, .24), width=2)
    layout = 'rtl' if rtl else 'ltr'
    # The German source edition has a two-line page title. A two-column
    # callout fits its shorter gap without moving the existing content.
    if bounds.height < 70:
        title_box = fitz.Rect(12, 6, 122, bounds.height - 4)
        text_box = fitz.Rect(134, 5, bounds.width - 12, bounds.height - 4)
        title_size, body_size = 12, 9.4
    else:
        title_box = fitz.Rect(12, 6, bounds.width - 12, 24)
        text_box = fitz.Rect(12, 24, bounds.width - 12, bounds.height - 4)
        title_size, body_size = 13.5, 10
    css = 'body{font-family:sans-serif;margin:0;padding:0}p{margin:0}'

    def draw(rect, value, size, weight, color):
        markup = (
            f'<p lang="{lang}" dir="{layout}" style="direction:{layout};'
            f'font-size:{size}pt;font-weight:{weight};line-height:1.17;color:{color};'
            f'text-align:{"right" if rtl else "left"}">{escape(value)}</p>'
        )
        space, scale = page.insert_htmlbox(rect, markup, css=css, scale_low=.85)
        if space < 0 or size * scale < 8.6:
            raise ValueError(f'Insufficient print space for {lang}: {size * scale:.2f} pt')
        if rtl:
            # The shaped Arabic fallback font needs the original Unicode for
            # search and copy. Align the title with the Arabic page margin.
            xref = page.get_contents()[-1]
            stream = panel.xref_stream(xref)
            shift = 0
            if weight == 'bold':
                lines = page.get_text('blocks', clip=rect)
                shift = rect.x1 - max(line[2] for line in lines if line[6] == 0)
            original = 'FEFF' + value.encode('utf-16-be').hex()
            panel.update_stream(
                xref,
                f'q 1 0 0 1 {shift:.4f} 0 cm\n/Span << /ActualText <{original}> >> BDC\n'.encode()
                + stream + b'\nEMC\nQ',
            )
    draw(title_box, title, title_size, 'bold', '#173b2b')
    draw(text_box, paragraph, body_size, 'normal', '#202620')
    panel.subset_fonts()
    return panel


def update_catalogues(copies):
    manifest = json.loads((CATALOGUES / f'manifest-{PREVIOUS}.json').read_text())
    print_assets.REV = RELEASE
    names = {}
    for lang, (title, paragraph) in copies.items():
        print_path = None
        for entry in manifest['documents']:
            kind = entry['id']
            if entry['language'] != lang or kind not in ('company', 'complete'):
                continue
            original = ROOT / entry['url'].lstrip('/')
            filename = entry['filename'].replace(PREVIOUS, RELEASE)
            target = CATALOGUES / filename
            temporary = target.with_suffix('.tmp')
            copyfile(original, temporary)
            with fitz.open(temporary) as updated:
                page = updated[PAGE_INDEX]
                bounds = panel_location(page, lang)
                with export_panel(bounds, lang, title, paragraph) as panel:
                    page.show_pdf_page(bounds, panel, 0)
                    updated.saveIncr()
                if print_path is None:
                    assert kind == 'company'
                    print_path = print_assets.svg_page(page, f'company-us-partners-{lang}')
            assert temporary.stat().st_size < 25 * 1024 * 1024, filename
            temporary.replace(target)
            names[original.name] = filename
            entry['print_pages'][PAGE_INDEX] = print_path
            entry.update(
                filename=filename, url=f'/assets/catalogues/{filename}',
                bytes=target.stat().st_size, sha256=sha256(target.read_bytes()).hexdigest(),
                revision=RELEASE, updated_at='2026-12-17',
            )
    manifest.update(revision=RELEASE, updated_at='2026-12-17')
    (CATALOGUES / f'manifest-{RELEASE}.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
    scripts = ROOT / 'assets/js'
    for name in ('catalogues', 'catalogue-print'):
        old_name = f'{name}-{PREVIOUS}-global-20261217.js'
        new_name = f'{name}-{RELEASE}.js'
        source = (scripts / old_name).read_text()
        (scripts / new_name).write_text(source.replace(f'manifest-{PREVIOUS}.json', f'manifest-{RELEASE}.json'))
        names[old_name] = new_name
    for path in (ROOT / 'catalogues').rglob('*.html'):
        source = path.read_text()
        for old, new in names.items():
            source = source.replace(old, new)
        path.write_text(source)


if __name__ == '__main__':
    copies, markup = homepage_copy()
    update_b2b(markup)
    update_catalogues(copies)
