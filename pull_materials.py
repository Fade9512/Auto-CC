"""Collect course instructions and downloadable source files for assignments."""

import argparse
import base64
import hashlib
import json
import mimetypes
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from browser import create_driver


ROOT = Path(__file__).resolve().parent
JS = ROOT / 'js' / 'materials'
STOP = {'the', 'and', 'for', 'with', 'from', 'this', 'that', 'your', 'here',
        'into', 'about', 'have', 'will', 'work', 'task', 'activity', 'submit',
        'submission', 'practice', 'write', 'writing', 'you', 'are', 'one',
        'evidence', 'language', 'post', 'class', 'student', 'academic'}
RESOURCE_TYPES = {'resource', 'page', 'folder'}


def run_js(driver, name, data=None):
    code = (JS / name).read_text(encoding='utf-8')
    return driver.eval_js(f'({code})({json.dumps(data, ensure_ascii=False)})')


def module_id(url):
    return parse_qs(urlparse(url).query).get('id', [''])[0]


def words(text):
    return {word for word in re.findall(r'[a-z]{4,}', text.lower()) if word not in STOP}


def rank_sources(assignment, section, resources):
    terms = words(assignment['title']) | words(assignment.get('description', '')[:1500])
    same_section_count = sum(resource['section_id'] == section['id'] for resource in resources)
    ranked = []
    for resource in resources:
        overlap = words(resource['title']) & terms
        same_section = resource['section_id'] == section['id']
        score = 5 * len(overlap) + (1 if same_section else 0)
        if same_section and not overlap and same_section_count > 3:
            continue
        if score:
            ranked.append({**resource, 'score': score,
                           'reason': ('同一章节；' if same_section else '') +
                                     (f"标题关键词：{', '.join(sorted(overlap))}" if overlap else '')})
    ranked.sort(key=lambda item: (-item['score'], item['title']))
    mandatory = [item for item in ranked if item['section_id'] == section['id']]
    selected = ranked[:6]
    for item in mandatory:
        if item['url'] not in {entry['url'] for entry in selected}:
            selected.append(item)
    return selected


def safe_name(value):
    return re.sub(r'[^\w.\-]+', '_', value, flags=re.UNICODE).strip('._')[:100] or 'file'


def section_excerpt(text, title, limit=1500):
    def window(position, before):
        start = max(0, position - before)
        if start:
            start = text.find('\n', start) + 1
        end = min(len(text), start + limit)
        if end < len(text):
            end = text.rfind('\n', start, end) or end
        return text[start:end].strip()

    terms = words(title)
    if not text or not terms:
        return text[:limit]
    requirement = next((match for term in terms
                        if (match := re.search(rf'\b{re.escape(term)}\b\s+requirements?\b',
                                               text, re.I))), None)
    if requirement:
        return window(requirement.start(), 350)
    positions = [match.start() for term in terms
                 for match in re.finditer(re.escape(term), text, re.I)]
    if not positions:
        return text[:limit]
    def weight(position):
        window = text[max(0, position - 250):position + 900].lower()
        return (sum(term in window for term in terms) +
                3 * ('requirements' in window) + 2 * ('assignment' in window))
    position = max(positions, key=weight)
    return window(position, 250)


def source_clues(text, limit=12):
    lines = [' '.join(line.split()) for line in text.splitlines()]
    clues = []
    for index, line in enumerate(lines):
        if re.search(r'\b(?:reread|readings?|source texts?)\b', line, re.I):
            clues.extend(next_line for next_line in lines[index:index + 5] if next_line)
    clues.extend(line for line in lines if line and re.search(
        r'\b(?:sources?|textbook|pages?\s+\d|bring|poster requirements)\b',
        line, re.I))
    return list(dict.fromkeys(clues))[:limit]


def unresolved_notes(title, description, direct_links):
    notes = []
    if not direct_links:
        notes.append('作业说明没有直接链接所需材料；课程资源仅按标题和章节匹配，需核对是否为原始资料。')
    if not description:
        notes.append('作业页未提供说明，请以课程章节原文及教师要求核对。')
    if re.search(r'worked on today|your completed paragraph|photo of your work|edited work',
                 f'{title} {description}', re.I):
        notes.append('作业要求个人课堂原稿或修改稿；课程资料不能代替你的作品。')
    if re.search(r'both readings|two readings', description, re.I) and not direct_links:
        notes.append('作业提到两篇阅读，但页面没有原文直链；请用章节中的阅读标题和教材页码核对。')
    return notes


def source_key(url):
    parsed = urlparse(url)
    identifier = module_id(url)
    return identifier or hashlib.sha256(url.encode()).hexdigest()[:12]


def filename_for(result, original_url):
    disposition = result.get('disposition', '')
    encoded = re.search(r"filename\*=UTF-8''([^;]+)", disposition, re.I)
    quoted = re.search(r'filename="?([^";]+)', disposition, re.I)
    name = unquote(encoded.group(1)) if encoded else quoted.group(1) if quoted else ''
    if not name:
        name = unquote(Path(urlparse(result['url']).path).name)
    if not name or '.' not in name:
        ext = mimetypes.guess_extension(result.get('mime', '')) or '.bin'
        name = f'{source_key(original_url)}{ext}'
    return safe_name(name)


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def fetch_and_save(driver, url, out, cache, max_bytes, depth=0):
    if url in cache:
        return cache[url]
    entry = {'source_url': url, 'kind': 'error', 'files': [], 'links': []}
    cache[url] = entry
    try:
        result = run_js(driver, 'fetch_source.js', {'url': url, 'max_bytes': max_bytes})
        entry['kind'] = result['kind']
        entry['resolved_url'] = result.get('url', url)
        if result['kind'] == 'binary':
            data = base64.b64decode(result.pop('base64'))
            if len(data) != result['length']:
                raise ValueError('Downloaded size mismatch')
            name = f"{source_key(url)}-{filename_for(result, url)}"
            path = out / 'files' / name
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists() and path.read_bytes() != data:
                raise ValueError(f'Existing material differs: {path}')
            if not path.exists():
                path.write_bytes(data)
            entry['files'].append(str(path.relative_to(out)))
            entry['bytes'] = len(data)
            entry['mime'] = result.get('mime', '')
        elif result['kind'] == 'html':
            path = out / 'pages' / f'{source_key(url)}.txt'
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(result['text'] + '\n', encoding='utf-8')
            entry['files'].append(str(path.relative_to(out)))
            entry['links'] = result['links']
            if depth < 1:
                for link in result['links']:
                    if urlparse(link['url']).path.startswith('/pluginfile.php/'):
                        child = fetch_and_save(driver, link['url'], out, cache, max_bytes, depth + 1)
                        entry['files'].extend(child['files'])
        else:
            entry['error'] = result.get('error', result['kind'])
            if result['kind'] == 'too_large':
                entry['bytes'] = result.get('length')
    except Exception as exc:
        entry['kind'] = 'error'
        entry['error'] = str(exc)
    return entry


def local_link(path, prefix=''):
    value = path.replace('\\', '/')
    return f'[{value}]({prefix}{value})' if value else '未读取到'


def render_markdown(report, prefix=''):
    lines = [f"# 课程 {report['course_id']}：作业材料", '',
             '资料来自课程页面和作业说明。关键词匹配只表示可能相关，请打开来源核对。', '']
    sources = report['sources']
    for assignment in report['assignments']:
        lines.extend([f"## {assignment['id']} {assignment['title']}", '',
                      f"- 作业：{assignment['url']}",
                      f"- 课程章节：{assignment['section_title']}",
                      f"- 章节原文：{local_link(assignment['section_file'], prefix)}", '',
                      '**作业说明（原文）**', '',
                      assignment['description'] or '页面没有提供可读取的说明。', '',
                      '**所在章节相关摘录**', '',
                      assignment['section_excerpt'] or '章节文本未读取到。', '',
                      '**已拉取或记录的资料**', ''])
        if not assignment['source_urls']:
            lines.extend(['- 没有发现可直接关联的线上资料。', ''])
        for detail in assignment['source_details']:
            url = detail['url']
            source = sources[url]
            local = ', '.join(local_link(path, prefix) for path in source['files']) or '未下载'
            lines.append(f"- [{detail['relation']}] {source.get('title', url)} — {url} → {local}")
            if detail.get('reason'):
                lines.append(f"  - 匹配依据：{detail['reason']}")
            if source.get('error'):
                lines.append(f"  - 读取结果：{source['error']}")
        if assignment['unresolved']:
            lines.extend(['', '**仍需补充**', ''])
            lines.extend(f"- {note}" for note in assignment['unresolved'])
        if assignment['candidate_sections']:
            lines.extend(['', '**可能相关的其他章节**', ''])
            for item in assignment['candidate_sections']:
                lines.append(f"- {item['title']} — {local_link(item['file'], prefix)}（匹配词 {item['overlap']} 个，章节距离 {item['distance']}）")
                lines.extend(f"  - 原文线索：{clue}" for clue in item['clues'])
        lines.append('')
    return '\n'.join(lines).rstrip() + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--course-id', type=int, required=True)
    parser.add_argument('--base-url')
    parser.add_argument('--browser', default='auto')
    parser.add_argument('--cdp-port', type=int, default=9222)
    parser.add_argument('--webdriver-url')
    parser.add_argument('--tab')
    parser.add_argument('--only', help='Comma-separated assignment IDs; default all assignments')
    parser.add_argument('--out', type=Path, default=ROOT / 'materials')
    parser.add_argument('--all-resources', action='store_true',
                        help='Download all indexed course resources, not only matched candidates')
    parser.add_argument('--selected-sections-only', action='store_true',
                        help='Skip searching other course sections for related instructions')
    parser.add_argument('--reuse-sections', action='store_true',
                        help='Reuse previously saved section text instead of opening every section again')
    parser.add_argument('--max-mb', type=int, default=25,
                        help='Maximum size of each fetched file in MB (default 25)')
    args = parser.parse_args()
    if args.max_mb < 1:
        parser.error('--max-mb must be positive')
    selected = {value.strip() for value in args.only.split(',')} if args.only else None
    if selected and ('' in selected or any(not value.isdigit() for value in selected)):
        parser.error('--only must contain numeric assignment IDs')
    out = args.out.resolve()
    previous = out / 'report.json'
    if args.reuse_sections and previous.exists():
        previous_course = json.loads(previous.read_text(encoding='utf-8')).get('course_id')
        if previous_course != args.course_id:
            parser.error('--reuse-sections points to materials from a different course')
    driver = create_driver(args.browser, args.cdp_port, args.webdriver_url, args.tab)
    parsed = urlparse(args.base_url or driver.url())
    if parsed.scheme not in ('http', 'https') or not parsed.netloc:
        raise ValueError('Provide --base-url or select a logged-in course tab')
    base = f'{parsed.scheme}://{parsed.netloc}'
    course_url = f'{base}/course/view.php?id={args.course_id}'
    driver.new_tab(course_url)
    try:
        driver.navigate(course_url)
        sections = run_js(driver, 'course_index.js')
        if not sections:
            raise RuntimeError('Course index unavailable; check login and course access')
        for section in sections:
            section['title'] = re.sub(r'\s+Highlighted$', '',
                re.sub(r'^Expand\s+Collapse\s+', '', section['title'])).strip()
        assignments = []
        resources = []
        for section in sections:
            for item in section['items']:
                item.update(section_id=section['id'], section_title=section['title'])
                if item['type'] == 'assign' and (not selected or module_id(item['url']) in selected):
                    assignments.append(item)
                elif item['type'] in RESOURCE_TYPES:
                    resources.append(item)
        if not assignments:
            raise RuntimeError('No matching assignments in course index')
        selected_ids = {item['section_id'] for item in assignments}
        cached_sections = 0
        for section in sections:
            if args.selected_sections_only and section['id'] not in selected_ids:
                continue
            url = f"{base}/course/section.php?id={section['id']}"
            path = out / 'sections' / f"{section['id']}.txt"
            if args.reuse_sections and path.exists():
                section['text'] = path.read_text(encoding='utf-8')
                section['file'] = str(path.relative_to(out))
                section['links'] = []
                cached_sections += 1
                continue
            try:
                driver.navigate(url)
                content = run_js(driver, 'page_content.js')
                section['text'] = content['text']
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content['text'] + '\n', encoding='utf-8')
                section['file'] = str(path.relative_to(out))
                section['links'] = content['links']
            except Exception as exc:
                section['error'] = str(exc)
                section['text'] = ''
                section['file'] = ''
                section['links'] = []
            print(f"section {section['id']}: {section['title'][:55]}", flush=True)
        if cached_sections:
            print(f'Reused {cached_sections} saved course sections', flush=True)
        by_section = {section['id']: section for section in sections}
        source_meta = {}
        source_meta.update({resource['url']: resource['title'] for resource in resources})
        prepared = []
        for item in assignments:
            identifier = module_id(item['url'])
            section = by_section[item['section_id']]
            driver.navigate(item['url'])
            content = run_js(driver, 'page_content.js')
            item['description'] = content['text']
            ranked = rank_sources({'title': item['title'], 'description': content['text']},
                                  section, resources)
            details = [{'url': link['url'], 'relation': '作业说明直接链接',
                        'reason': '', 'title': link['title']} for link in content['links']]
            details += [{'url': resource['url'], 'relation': '课程资源候选',
                         'reason': resource['reason'], 'title': resource['title']}
                        for resource in ranked]
            if args.all_resources:
                details += [{'url': resource['url'], 'relation': '课程资料库',
                             'reason': '', 'title': resource['title']}
                            for resource in resources]
            details = list({detail['url']: detail for detail in reversed(details)}.values())[::-1]
            links = [detail['url'] for detail in details]
            for resource in ranked:
                source_meta.setdefault(resource['url'], resource['title'])
            for link in content['links']:
                source_meta.setdefault(link['url'], link['title'] or link['url'])
            item['source_urls'] = links
            item['source_details'] = details
            item['candidate_sections'] = []
            terms = words(item['title']) | words(content['text'][:1500])
            current_position = sections.index(section)
            for position, other in enumerate(sections):
                if other['id'] == section['id'] or not other.get('text'):
                    continue
                overlap = terms & words(other['text'])
                if len(overlap) >= 3:
                    distance = abs(position - current_position)
                    item['candidate_sections'].append({'title': other['title'],
                        'file': other['file'], 'overlap': len(overlap),
                        'distance': distance, 'score': len(overlap) / (distance + 1),
                        'clues': source_clues(other['text'])})
            item['candidate_sections'] = sorted(item['candidate_sections'],
                key=lambda other: -other['score'])[:4]
            prepared.append({'id': identifier, 'title': item['title'], 'url': item['url'],
                'section_title': section['title'], 'section_file': section.get('file', ''),
                'section_excerpt': section_excerpt(section.get('text', ''), item['title']),
                'description': content['text'], 'source_urls': links, 'source_details': details,
                'unresolved': unresolved_notes(item['title'], content['text'], content['links']),
                'candidate_sections': item['candidate_sections']})
            print(f"assignment {identifier}: {item['title']}", flush=True)
        cache = {}
        to_fetch = list(dict.fromkeys(url for item in prepared for url in item['source_urls']))
        for index, url in enumerate(to_fetch, 1):
            source = fetch_and_save(driver, url, out, cache, args.max_mb * 1024 * 1024)
            source['title'] = source_meta.get(url, url)
            print(f"material {index}/{len(to_fetch)}: {source['kind']} {url}", flush=True)
        report = {'course_id': args.course_id,
                  'generated_at_utc': datetime.now(timezone.utc).isoformat(),
                  'course_url': course_url, 'assignments': prepared, 'sources': cache,
                  'section_count': len(sections), 'sections_scanned': sum(bool(s.get('file')) for s in sections)}
        write_json(out / 'report.json', report)
        (out / 'report.md').write_text(render_markdown(report), encoding='utf-8')
        for assignment in prepared:
            path = out / 'assignments' / f"{assignment['id']}.md"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(render_markdown({**report, 'assignments': [assignment]}, '../'),
                            encoding='utf-8')
        print(f"Saved {len(prepared)} assignments and {len(cache)} sources to {out}")
        return 1 if any(source['kind'] in ('error', 'too_large') for source in cache.values()) else 0
    finally:
        driver.close_tab()


if __name__ == '__main__':
    raise SystemExit(main())
