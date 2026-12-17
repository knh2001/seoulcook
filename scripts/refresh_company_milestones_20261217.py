"""Publish the translated 2026 company milestones and A4 print insert."""
import argparse
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re
from shutil import copyfile

import pymupdf as fitz

from refresh_catalogues import H, ROOT, W, header, textbox
import reflect_low_sodium as print_assets


CATALOGUES = ROOT / 'assets/catalogues'
PREVIOUS = '20261126-dipping'
REVISION = '20261217-milestones'
INSERT_INDEX = 2
DATA = json.loads((ROOT / 'content/milestones-20261217.json').read_text())
DATE = DATA['signing_date']
ARTICLE = DATA['article_url']
BRAND_STORY = DATA['brand_story_url']
TRANSLATIONS = DATA['languages']
PHOTO_DIGEST = '01ef3b4034ff6a39368bdfa60456ae0f65a54f96c2d4e65fd932e6d1574bcd26'
HIGHLIGHT = '#183b31'


def source_tag(lang):
    return f'lang="{lang}" dir="{"rtl" if lang == "ar" else "ltr"}" data-agreement-language="{lang}"' + (' hidden' if lang != 'ko' else '')


def render_about():
    path = ROOT / 'about/index.html'
    content = path.read_text()
    event = re.compile(r'        <article class="tl-event"(?: id="fengshan-agreement")?>\n(?:(?!        </article>)[\s\S])*?        </article>')
    editions = [match for match in event.finditer(content) if 'idxno=1433' in match.group()]
    assert len(editions) == 1, 'Expected a single Fengshan agreement'
    old_event = editions[0].group()
    legacy_script = '<script src="/assets/js/agreement-language-20261217.js" defer></script>'
    photo_tag = re.search(r'            <img [^\n]+', old_event).group()
    headline_ko = '‘콩의 주산지’ 두만강 유역서 K-푸드테크 꽃피운다… 서울쿡·중국 봉산식품, 전략적 업무협약 체결'
    headline_en = 'K-food tech in the Tumen River soybean region: SeoulCook and China’s Fengshan Foods sign a strategic agreement'

    new_event = ['        <article class="tl-event" id="fengshan-agreement">']
    for lang, copy in TRANSLATIONS.items():
        headline = {'ko': headline_ko, 'en': headline_en}.get(lang, copy['title'])
        date = f'<time datetime="{DATE}">{escape(copy["date"])}</time>'
        new_event.extend([
            f'          <div {source_tag(lang)}>',
            f'            <h3>{escape(headline)}</h3>',
            '            <ul class="tl-summary">',
            '              <li>' + escape(copy['signing']).format(date=date) + '</li>',
            f'              <li>{escape(copy["support"])}</li>',
            f'              <li>{escape(copy["plans"])}</li>',
            '            </ul>',
            '          </div>',
        ])
    new_event.extend(['          <figure class="tl-fig">', photo_tag, '            <figcaption>'])
    for lang, copy in TRANSLATIONS.items():
        new_event.append(f'              <span {source_tag(lang)}>{escape(copy["caption"])}</span>')
    new_event.extend(['            </figcaption>', '          </figure>',
                      f'          <a class="btn btn-o btn-sm" href="{escape(ARTICLE)}">'])
    for lang, copy in TRANSLATIONS.items():
        new_event.append(f'            <span {source_tag(lang)}>{escape(copy["article_link"])}</span>')
    new_event.extend(['          </a>', '        </article>'])

    content = content.replace(old_event, '\n'.join(new_event), 1)
    content = content.replace(legacy_script + '\n', '')
    content = '\n'.join(
        line for line in content.split('\n')
        if '.tl-language' not in line and '[data-agreement-localized]' not in line
    )

    gist_pattern = re.compile(r'        <article class="tl-event"(?: id="gist-research-agreement")?>\n(?:(?!        </article>)[\s\S])*?        </article>')
    gist_matches = [match.group() for match in gist_pattern.finditer(content)
                    if '2027-02-28' in match.group() or 'id="gist-research-agreement"' in match.group()]
    assert len(gist_matches) == 1
    gist = ['        <article class="tl-event" id="gist-research-agreement">']
    for lang, copy in TRANSLATIONS.items():
        gist.extend([
            f'          <div {source_tag(lang)}>',
            f'            <h3>{escape(copy["gist"])}</h3>',
            f'            <p>{escape(copy["gist_period"])}</p>',
            '          </div>',
        ])
    gist.append('        </article>')
    content = content.replace(gist_matches[0], '\n'.join(gist), 1)
    path.write_text(content)


def milestone_page(lang, copy, photo):
    document = fitz.open()
    page = document.new_page(width=W, height=H)
    header(page, copy['section'], lang)
    textbox(page, (48, 161, 547, 215), copy['title'], lang, 21, True, HIGHLIGHT)
    rtl = (lang == 'ar')
    for y, height, item in [
        (224, 38, copy['signing'].format(date=copy['date'])),
        (268, 41, copy['support']),
        (314, 51, copy['plans']),
    ]:
        x = 544 if rtl else 52
        page.draw_circle((x, y + 9), 1.8, color=None, fill=(.09, .23, .19))
        bounds = (48, y, 531, y + height) if rtl else (65, y, 547, y + height)
        textbox(page, bounds, item, lang, 12)
    image = fitz.Rect(115, 372, 480, 645.14)
    page.insert_image(image, filename=str(photo))
    page.insert_link({'kind': fitz.LINK_URI, 'from': image, 'uri': ARTICLE})
    textbox(page, (48, 655, 547, 681), copy['caption'], lang, 9, color='#54554f')
    textbox(page, (48, 685, 547, 704), copy['article_link'], lang, 10, True, HIGHLIGHT)
    textbox(page, (48, 706, 547, 722), ARTICLE, 'en', 8, color=HIGHLIGHT,
            align='right' if rtl else 'left')
    page.insert_link({'kind': fitz.LINK_URI, 'from': fitz.Rect(48, 684, 547, 724), 'uri': ARTICLE})
    page.draw_line(fitz.Point(48, 739), fitz.Point(547, 739), color=(.85, .85, .83), width=.5)
    textbox(page, (48, 751, 547, 788), copy['gist'], lang, 10, True, HIGHLIGHT)
    textbox(page, (48, 795, 547, 819), copy['gist_period'], lang, 9, color='#54554f')
    document.subset_fonts()
    return document


def build_documents(photo):
    previous = CATALOGUES / f'manifest-{PREVIOUS}.json'
    metadata = json.loads(previous.read_text())
    print_assets.REV = REVISION
    edits = {}
    for lang, copy in TRANSLATIONS.items():
        insert = milestone_page(lang, copy, photo)
        print_page = print_assets.svg_page(insert[0], f'company-milestones-{lang}')
        for entry in metadata['documents']:
            if entry['id'] not in ('company', 'complete') or entry['language'] != lang:
                continue
            original = ROOT / entry['url'].lstrip('/')
            stem = (f'seoulcook-company-profile-{lang}' if entry['id'] == 'company'
                    else f'seoulcook-company-product-catalogue-{lang}')
            target = CATALOGUES / f'{stem}-{REVISION}.pdf'
            temporary = target.with_suffix('.tmp')
            copyfile(original, temporary)
            with fitz.open(temporary) as document:
                assert len(document) == entry['pages']
                document.insert_pdf(insert, start_at=INSERT_INDEX)
                document.saveIncr()
            assert temporary.stat().st_size < 25 * 1024 * 1024, target
            temporary.replace(target)
            with fitz.open(target) as output:
                page = output[INSERT_INDEX]
                assert len(output) == entry['pages'] + 1
                assert [link['uri'] for link in page.get_links()] == [ARTICLE] * 2
                edits[original.name] = target.name
                entry.update(url=f'/assets/catalogues/{target.name}', filename=target.name,
                             pages=len(output), bytes=target.stat().st_size,
                             sha256=sha256(target.read_bytes()).hexdigest(),
                             revision=REVISION, updated_at='2026-12-17')
            entry['print_pages'].insert(INSERT_INDEX, print_page)
        insert.close()
    metadata.update(revision=REVISION, updated_at='2026-12-17')
    (CATALOGUES / f'manifest-{REVISION}.json').write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + '\n')
    for prefix in ('catalogues', 'catalogue-print'):
        original = ROOT / f'assets/js/{prefix}-{PREVIOUS}.js'
        revised = ROOT / f'assets/js/{prefix}-{REVISION}.js'
        revised.write_text(original.read_text().replace(f'manifest-{PREVIOUS}.json', f'manifest-{REVISION}.json'))
    for path in (ROOT / 'catalogues').rglob('*.html'):
        text = path.read_text()
        for prefix in ('catalogues', 'catalogue-print'):
            text = text.replace(f'{prefix}-{PREVIOUS}.js', f'{prefix}-{REVISION}.js')
        for original, new in edits.items():
            text = text.replace(original, new)
        path.write_text(text)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('photo', type=Path, nargs='?', help='Original signing photo from Budda News')
    parser.add_argument('--site-only', action='store_true', help='Refresh the brand story without changing the PDFs')
    args = parser.parse_args()
    if not args.site_only and (args.photo is None or sha256(args.photo.read_bytes()).hexdigest() != PHOTO_DIGEST):
        parser.error('Original signing photo required for PDF generation')
    render_about()
    if not args.site_only:
        build_documents(args.photo)


if __name__ == '__main__':
    main()
