"""List file-upload assignment requirements from a logged-in CloudCampus course.

The live mode only navigates pages and reads their DOM. It never edits a
submission. Snapshot mode can rebuild a report from earlier scan files.
"""

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from browser import create_driver


INDEX_JS = r"""(() => [...document.querySelectorAll('tr')].map(row => {
  const link = row.querySelector('a[href*="/mod/assign/view.php"]');
  return link && {
    title: link.textContent.trim(), url: link.href,
    section: row.querySelector('td')?.textContent.trim().replace(/\s+/g, ' ') || ''
  };
}).filter(Boolean))()"""

VIEW_JS = r"""(() => {
  const main = document.querySelector('#region-main, main') || document.body;
  const selectors = ['#intro', '.activity-description .no-overflow',
    '.activity-description', '.mod_introbox', '.generalbox.intro'];
  const intro = selectors.map(selector => main.querySelector(selector))
    .find(node => node && node.innerText.trim());
  const text = main.innerText || '';
  const statusRow = [...main.querySelectorAll('tr')].find(row =>
    /^(Submission status|提交状态)\s*$/i.test(row.querySelector('th, td')?.innerText.trim() || ''));
  return {
    description: intro?.innerText.trim() || '',
    description_links: intro ? [...intro.querySelectorAll('a[href]')].map(a =>
      ({text:a.innerText.trim(), url:a.href})) : [],
    status: statusRow?.innerText.replace(/\s+/g, ' ').trim() || '',
    submission_types: (text.match(/(?:Submission types|提交类型)\s*([^\n]+)/i) || [])[1]?.trim() || ''
  };
})()"""

EDITOR_JS = r"""(() => {
  const main = document.querySelector('#region-main, main') || document.body;
  const form = main.querySelector('form#mform1, form.mform, form[action*="editsubmission"]');
  const manager = form?.querySelector('[id*="assignsubmission_file_filemanager"], [name*="assignsubmission_file"], .filemanager, .fp-btn-add a');
  const online = form?.querySelector('[id*="onlinetext"], [name*="onlinetext"]');
  const restrictions = manager?.closest('.fitem')?.querySelector('.fp-restrictions') ||
    form?.querySelector('.fp-restrictions');
  const isEditor = new URL(location.href).searchParams.get('action') === 'editsubmission' &&
    !!form && !!form.querySelector('[name="submitbutton"], #id_submitbutton, .fp-btn-add a, [id*="onlinetext"], [name*="onlinetext"]');
  return {
    editor_available: isEditor,
    file_upload: isEditor ? !!manager : null,
    online_text: isEditor ? !!online : null,
    upload_constraints: restrictions?.innerText.trim() || ''
  };
})()"""


def assignment_id(url):
    return parse_qs(urlparse(url).query).get('id', [''])[0]


def normalize_snapshot_description(description):
    """Remove old scanner's course-navigation prefix without rewriting the task."""
    text = (description or '').strip()
    if 'Completion requirements' in text:
        text = text.rsplit('Completion requirements', 1)[1].strip()
    text = re.sub(
        r'^Opened:\s*[^,]+,\s*\d+\s+\w+\s+\d{4},\s*\d{1,2}:\d{2}\s*[AP]M\s*',
        '', text, flags=re.IGNORECASE,
    )
    return text.strip()


def load_snapshot(inventory_path, forms_path, course_id):
    inventory = json.loads(Path(inventory_path).read_text(encoding='utf-8'))
    if int(inventory['course_id']) != course_id:
        raise ValueError('Snapshot course ID does not match --course-id')
    forms = json.loads(Path(forms_path).read_text(encoding='utf-8'))
    by_id = {assignment_id(item['url']): item for item in forms}
    result = []
    for item in inventory['assignments']:
        form = by_id.get(assignment_id(item['url']), {}).get('editor', {})
        result.append({
            'id': assignment_id(item['url']),
            'title': item['title'],
            'url': item['url'],
            'section': (item.get('cells') or [''])[0],
            'description': normalize_snapshot_description(item.get('description')),
            'description_links': [],
            'status': item.get('status', ''),
            'submission_types': '',
            'file_upload': form.get('file'),
            'online_text': form.get('online'),
            'upload_constraints': (form.get('fileTypes') or '').strip(),
            'warning': '' if form else 'No matching editor snapshot',
        })
    return result


def collect_live(args):
    driver = create_driver(args.browser, args.cdp_port, args.webdriver_url, args.tab)
    parsed = urlparse(args.base_url or driver.url())
    if parsed.scheme not in ('http', 'https') or not parsed.netloc:
        raise ValueError('Provide --base-url or select a logged-in course tab')
    base = f'{parsed.scheme}://{parsed.netloc}'
    driver.new_tab(f'{base}/mod/assign/index.php?id={args.course_id}')
    try:
        driver.wait_for('Boolean(document.querySelector("#region-main, main"))')
        if not driver.eval_js('location.pathname.includes("/mod/assign/index.php")'):
            raise RuntimeError('Assignment index unavailable; check browser login and course access')
        index = driver.eval_js(INDEX_JS)
        if not index:
            raise RuntimeError('No assignment rows found; check course access and page layout')
        seen = set()
        results = []
        for item in index:
            identifier = assignment_id(item['url'])
            if not identifier or identifier in seen:
                continue
            seen.add(identifier)
            record = {'id': identifier, **item, 'file_upload': None,
                      'online_text': None, 'upload_constraints': '',
                      'description': '', 'description_links': [],
                      'status': '', 'submission_types': '', 'warning': ''}
            try:
                driver.navigate(item['url'])
                record.update(driver.eval_js(VIEW_JS))
                driver.navigate(f"{item['url']}&action=editsubmission")
                editor = driver.eval_js(EDITOR_JS)
                if editor['editor_available']:
                    record.update({key: editor[key] for key in
                                   ('file_upload', 'online_text', 'upload_constraints')})
                else:
                    record['warning'] = 'Submission editor unavailable; upload type unverified'
            except Exception as exc:
                record['warning'] = f'Could not inspect assignment: {exc}'
            results.append(record)
        return results
    finally:
        driver.close_tab()


def build_report(course_id, assignments, source):
    uploads = [item for item in assignments if item['file_upload'] is True]
    unverified = [item for item in assignments if item['file_upload'] is None]
    excluded = [item for item in assignments if item['file_upload'] is False]
    return {
        'course_id': course_id,
        'source': source,
        'generated_at_utc': datetime.now(timezone.utc).isoformat(),
        'scanned_count': len(assignments),
        'upload_count': len(uploads),
        'unverified_count': len(unverified),
        'missing_description_count': sum(not item['description'] for item in uploads),
        'upload_assignments': uploads,
        'unverified_assignments': unverified,
        'other_assignments': excluded,
    }


def markdown(report):
    lines = [f"# 课程 {report['course_id']}：材料上传作业要求", '',
             f"来源：{'当前网站' if report['source'] == 'live' else '既有扫描快照'}。"
             f"共检查 {report['scanned_count']} 项作业，确认可上传文件 "
             f"{report['upload_count']} 项，上传类型待确认 {report['unverified_count']} 项，"
             f"上传作业中有 {report['missing_description_count']} 项未读取到说明。",
             '', '以下仅转录作业页面与提交表单中的要求；不表示已制作或提交材料。', '']
    for number, item in enumerate(report['upload_assignments'], 1):
        constraints = ' '.join(item['upload_constraints'].split()) or '页面未列明'
        lines.extend([f"## {number}. {item['title']}（ID {item['id']}）", '',
                      f"- 作业链接：{item['url']}",
                      f"- 所属章节：{item['section'] or '未显示'}",
                      f"- 提交状态：{item['status'] or '未读取到'}",
                      f"- 提交方式：文件上传{'、在线文字' if item['online_text'] else ''}",
                      f"- 上传限制：{constraints}",
                      '', '**作业要求（原文）**', '',
                      item['description'] or '页面未读取到作业说明，请打开链接核对。', ''])
        for link in item['description_links']:
            lines.append(f"- 说明中的链接：{link['text'] or link['url']} — {link['url']}")
        if item['warning']:
            lines.extend(['', f"- 读取提示：{item['warning']}"])
        lines.append('')
    if report['unverified_assignments']:
        lines.extend(['## 上传类型待确认', '',
                      '以下作业的提交编辑页无法确认上传设置，不能据此排除文件上传。', ''])
        for item in report['unverified_assignments']:
            lines.extend([f"- {item['title']} — {item['url']} ({item['warning']})"])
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
    parser.add_argument('--from-scan', help='Existing inventory.json for offline report')
    parser.add_argument('--forms', help='Existing assignment_forms.json for offline report')
    parser.add_argument('--out', default='upload_requirements.md')
    args = parser.parse_args()
    if bool(args.from_scan) != bool(args.forms):
        parser.error('--from-scan and --forms must be used together')
    source = 'snapshot' if args.from_scan else 'live'
    assignments = (load_snapshot(args.from_scan, args.forms, args.course_id)
                   if source == 'snapshot' else collect_live(args))
    report = build_report(args.course_id, assignments, source)
    target = Path(args.out)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(markdown(report), encoding='utf-8')
    json_path = target.with_suffix('.json')
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'{target} | {json_path} | uploads={report["upload_count"]} '
          f'unverified={report["unverified_count"]}')
    return 2 if report['unverified_count'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
