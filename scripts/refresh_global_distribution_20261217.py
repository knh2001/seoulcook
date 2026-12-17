"""Build the approved global distribution copy for web, PDF and A4 print."""
from hashlib import sha256
from html import escape
import json
from math import ceil, floor
import re
from shutil import copyfile

import pymupdf as fitz

from refresh_catalogues import ROOT, textbox
import reflect_low_sodium as print_assets


LANGUAGES = ('ko', 'en', 'es', 'zh', 'ja', 'ar', 'fr', 'de', 'it')
PREVIOUS = '20261217-us-partners'
ORIGINAL = '20261217-milestones'
RELEASE = '20261217-global-partners'
PAGE_INDEX = 6
CATALOGUES = ROOT / 'assets/catalogues'
COPY_FILE = ROOT / 'content/global-distribution-20261217.json'
START_MARKER = '<!-- Global distribution appeal -->'
END_MARKER = '<!-- End global distribution appeal -->'
ORIGINAL_KICKERS = ('United States · Priority Market', 'United States')


def language_spans(language_texts):
    spans = []
    for language, message in language_texts.items():
        direction = 'rtl' if language == 'ar' else 'ltr'
        hidden = ' hidden' if language != 'ko' else ''
        spans.append(f'<span lang="{language}" dir="{direction}" translate="no" '
                     f'data-agreement-language="{language}"{hidden}>{escape(message)}</span>')
    return spans


def website_markup(copies):
    def elements(key):
        return ['  ' + span for span in language_spans({lang: copy[key] for lang, copy in copies.items()})]

    lines = [START_MARKER, '<span class="kicker">', *elements('label'), '</span>',
             '<h2>', *elements('title'), '</h2>']
    for position in range(3):
        spans = language_spans({lang: copy['paragraphs'][position] for lang, copy in copies.items()})
        lines.extend(['<p class="lead" style="margin-top:18px">',
                      *('  ' + span for span in spans), '</p>'])
    return [*lines, END_MARKER]


def update_website(copies):
    for filename, kicker in zip(('index.html', 'b2b/index.html'), ORIGINAL_KICKERS, strict=True):
        path = ROOT / filename
        source = path.read_text()
        if START_MARKER in source:
            first = source.index(START_MARKER)
            last = source.index(END_MARKER, first) + len(END_MARKER)
        else:
            first = source.index(f'<span class="kicker">{kicker}</span>')
            last = source.index('</p>', first) + len('</p>')
            assert '서울쿡과 함께할 미국 유통 파트너를 찾습니다' in source[first:last]
        indent = ' ' * (first - source.rindex('\n', 0, first) - 1)
        fragment = ('\n' + indent).join(website_markup(copies))
        path.write_text(source[:first] + fragment + source[last:])


def panel_copy(bounds, language, copy):
    with fitz.open() as panel:
        page = panel.new_page(width=bounds.width, height=bounds.height)
        page.draw_rect(page.rect, fill=(.954, .970, .957), color=None)
        rtl = language == 'ar'
        edge = page.rect.width if rtl else 0
        page.draw_line((edge, 0), (edge, page.rect.height), color=(.15, .37, .24), width=2)
        direction = 'rtl' if rtl else 'ltr'
        attributes = (f'lang="{language}" dir="{direction}" '
                      f'style="direction:{direction};text-align:start"')
        css = ('body{font-family:sans-serif;margin:0;padding:0}'
               'h1{font-size:14pt;line-height:1.16;margin:0 0 5pt;color:#173b2b}'
               'p{font-size:10.5pt;line-height:1.17;margin:0 0 4pt;color:#202620}'
               'p:last-child{margin-bottom:0}')
        markup = f'<h1 {attributes}>{escape(copy["title"])}</h1>'
        markup += ''.join(f'<p {attributes}>{escape(paragraph)}</p>' for paragraph in copy['paragraphs'])
        rect = fitz.Rect(12, 9, page.rect.width - 12, page.rect.height - 7)
        spare, scale = page.insert_htmlbox(rect, markup, css=css, scale_low=.91)
        if spare < 0:
            raise ValueError(f'{language} copy needs more room than {bounds.height:.1f} pt')
        if rtl:
            # The shaped fallback uses presentation forms in visual order.
            # Supply the approved logical text to screen readers and copy/paste.
            xref = page.get_contents()[-1]
            logical = '\n\n'.join([copy['title'], *copy['paragraphs']])
            encoded = 'FEFF' + logical.encode('utf-16-be').hex()
            panel.update_stream(xref, f'/Span << /ActualText <{encoded}> >> BDC\n'.encode()
                                + panel.xref_stream(xref) + b'\nEMC')
        panel.subset_fonts()
        print(f'{language} panel {bounds.height:.0f} pt, body {10.5 * scale:.1f} pt, spare {spare:.1f} pt')
        return panel.tobytes()


def revise_export_page(updated, original, language, copy):
    page = updated[PAGE_INDEX]
    blocks = [item for item in page.get_text('blocks') if item[6] == 0]
    title = [block for block in blocks if 94 <= block[1] < 130]
    title_bottom = max(block[3] for block in title)
    intro = [block for block in blocks if title_bottom < block[1] < 245]
    assert intro, language
    intro_box = fitz.Rect(42, floor(min(row[1] for row in intro)),
                          558, ceil(max(row[3] for row in intro)))
    steps = fitz.Rect(42, 276, 558, 377)
    destination = steps + (0, 45, 0, 45)
    moved = [intro_box, steps]
    if language == 'de':
        # This original heading wraps in German. Keep the wording in one line
        # to give the approved text the same type size as the other editions.
        moved.append(fitz.Rect(42, 96, 558, ceil(title_bottom)))
        title_bottom = 130
    bounds = fitz.Rect(48, ceil(title_bottom) + 8, 547, 310)
    data = panel_copy(bounds, language, copy)

    # Reposition the generic introduction and the original four buying steps.
    # Remove their old text before laying in the approved, longer copy.
    for region in moved:
        page.add_redact_annot(region, fill=(1, 1, 1), cross_out=False)
    page.apply_redactions(images=0, graphics=1)
    if language == 'de':
        textbox(page, (48, 100, 547, 137), ' '.join(title[0][4].split()), 'de', 23, True, '#151515')
    page.show_pdf_page(destination, original, PAGE_INDEX, clip=steps)
    small_intro_top = 644
    new_intro = intro_box + (0, small_intro_top - intro_box.y0, 0, small_intro_top - intro_box.y0)
    page.show_pdf_page(new_intro, original, PAGE_INDEX, clip=intro_box)
    with fitz.open(stream=data, filetype='pdf') as panel:
        page.show_pdf_page(bounds, panel, 0)
    return page


def update_catalogues(copies):
    def manifest(release):
        return json.loads((CATALOGUES / f'manifest-{release}.json').read_text())

    manifest_data = manifest(PREVIOUS)
    original_entries = {(item['language'], item['id']): item for item in manifest(ORIGINAL)['documents']}
    print_assets.REV = RELEASE
    print_pages = {}
    for entry in manifest_data['documents']:
        language, kind = entry['language'], entry['id']
        if kind not in ('company', 'complete'):
            continue
        baseline_asset = original_entries[(language, kind)]
        source = ROOT / baseline_asset['url'].lstrip('/')
        filename = entry['filename'].replace(PREVIOUS, RELEASE)
        target = CATALOGUES / filename
        temporary = target.with_suffix('.tmp')
        copyfile(source, temporary)
        with fitz.open(temporary) as updated, fitz.open(source) as original:
            page = revise_export_page(updated, original, language, copies[language])
            updated.saveIncr()
            if kind == 'company':
                print_pages[language] = print_assets.svg_page(page, f'company-global-partners-{language}')
        assert temporary.stat().st_size < 25 * 1024 * 1024, filename
        temporary.replace(target)
        entry.update(filename=filename, url=f'/assets/catalogues/{filename}',
                     bytes=target.stat().st_size, sha256=sha256(target.read_bytes()).hexdigest(),
                     revision=RELEASE, updated_at='2026-12-17')
    for entry in manifest_data['documents']:
        if entry['id'] in ('company', 'complete'):
            entry['print_pages'][PAGE_INDEX] = print_pages[entry['language']]
    manifest_data.update(revision=RELEASE, updated_at='2026-12-17')
    (CATALOGUES / f'manifest-{RELEASE}.json').write_text(json.dumps(manifest_data, ensure_ascii=False, indent=2) + '\n')
    for name in ('catalogues', 'catalogue-print'):
        scripts = ROOT / 'assets/js'
        original = (scripts / f'{name}-{PREVIOUS}.js').read_text()
        (scripts / f'{name}-{RELEASE}.js').write_text(original.replace(PREVIOUS, RELEASE))
    for path in (ROOT / 'catalogues').rglob('*.html'):
        revised = re.sub(r'(catalogue(?:-print|s)|seoulcook-company-product-catalogue-(?:ko|en))-'
                         + PREVIOUS + r'(?=\.(?:js|pdf))', rf'\g<1>-{RELEASE}', path.read_text())
        path.write_text(revised)


if __name__ == '__main__':
    copies = json.loads(COPY_FILE.read_text())
    assert tuple(copies) == LANGUAGES
    assert all(len(value['paragraphs']) == 3 for value in copies.values())
    update_website(copies)
    update_catalogues(copies)
