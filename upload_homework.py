"""Batch submit completed assignment files named after Moodle assignment IDs."""

import argparse
import base64
import json
import mimetypes
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from browser import create_driver


ROOT = Path(__file__).resolve().parent
JS = ROOT / 'js' / 'homework'
MIME = {
    '.mp3': 'audio/mpeg', '.m4a': 'audio/mp4', '.wav': 'audio/wav',
    '.ogg': 'audio/ogg', '.opus': 'audio/ogg', '.webm': 'audio/webm',
    '.aac': 'audio/aac', '.flac': 'audio/flac', '.wma': 'audio/x-ms-wma',
    '.xmind': 'application/zip', '.mm': 'application/xml',
}
FILENAME = re.compile(r'^(\d+)\.([A-Za-z0-9]+)$')
UNSAFE_EXTENSIONS = {'.exe', '.bat', '.cmd', '.ps1', '.js', '.py', '.sh',
                     '.dll', '.msi', '.scr', '.com', '.lnk'}


def run_js(driver, name, data=None):
    code = (JS / name).read_text(encoding='utf-8')
    return driver.eval_js(f'({code})({json.dumps(data, ensure_ascii=False)})')


def scan_files(directory, selected=None):
    if not directory.is_dir():
        raise FileNotFoundError(f'Homework directory does not exist: {directory}')
    items = []
    for path in sorted(directory.iterdir(), key=lambda item: item.name.lower()):
        if path.name.startswith('.'):
            continue
        match = FILENAME.fullmatch(path.name)
        if selected and (not match or match.group(1) not in selected):
            continue
        entry = {'file': path.name, 'id': match.group(1) if match else None,
                 'bytes': path.stat().st_size if path.is_file() else 0}
        if not path.is_file() or not match:
            entry.update(status='invalid_name', detail='Use one file named assignmentID.extension')
        elif path.suffix.lower() in UNSAFE_EXTENSIONS:
            entry.update(status='unsupported_type', detail='Executable or script files are not assignment material')
        elif not entry['bytes']:
            entry.update(status='empty_file', detail='Assignment file is empty')
        else:
            entry.update(status='ready', detail='')
        items.append(entry)
    by_id = {}
    for item in items:
        if item['status'] == 'ready':
            by_id.setdefault(item['id'], []).append(item)
    for group in by_id.values():
        if len(group) > 1:
            for item in group:
                item.update(status='duplicate_id', detail='More than one file has this assignment ID')
    return items


def submitted(state):
    return bool(re.match(r'^Submitted(?: for grading| late)?\b', state.get('status', ''), re.I))


def no_submission(state):
    return bool(re.match(r'^(?:No submissions? have been made yet|No attempt|No submission)\b',
                         state.get('status', ''), re.I))


def file_visible(state, filename):
    return filename in state.get('file_names', [])


def wait_state(driver, condition, timeout=35):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        try:
            last = run_js(driver, 'page_state.js')
            if condition(last):
                return last
        except Exception:
            pass
        time.sleep(0.5)
    raise TimeoutError(f'Page state did not update: {last}')


def wait_draft(driver, filename, timeout=45):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        last = run_js(driver, 'draft_files.js')
        if last.get('ok') and filename in last.get('names', []):
            return last
        time.sleep(0.5)
    raise TimeoutError(f'Uploaded file not found in Moodle draft area: {last}')


def process_file(driver, assignment, item, directory, confirm_original_work=False):
    filename = item['file']
    driver.navigate(assignment['url'])
    state = run_js(driver, 'page_state.js')
    if submitted(state):
        if file_visible(state, filename):
            return 'skipped_submitted', 'Matching file already submitted', state
        return 'submitted_different_file', 'Assignment submitted with a different filename; manual review needed', state
    if state['file_names']:
        return 'skipped_existing', 'Submission already contains files', state
    if not no_submission(state):
        return 'skipped_existing', f'Unexpected or existing submission status: {state["status"]}', state

    driver.navigate(f"{assignment['url']}&action=editsubmission")
    state = run_js(driver, 'page_state.js')
    if not state['file_picker'] or not state['save']:
        return 'upload_unavailable', 'File submission editor unavailable', state
    allowed = state.get('allowed_extensions', [])
    if allowed and Path(filename).suffix.lower() not in allowed:
        return 'type_not_allowed', f'Allowed extensions: {", ".join(allowed)}', state

    draft = run_js(driver, 'draft_files.js')
    existing = draft.get('names', []) if draft.get('ok') else []
    if existing and existing != [filename]:
        return 'skipped_existing', f'Draft area already contains files: {existing}', state
    if not existing:
        payload = {
            'name': filename,
            'mime': MIME.get(Path(filename).suffix.lower()) or
                    mimetypes.guess_type(filename)[0] or 'application/octet-stream',
            'base64': base64.b64encode((directory / filename).read_bytes()).decode('ascii'),
        }
        upload = run_js(driver, 'upload_file.js', payload)
        del payload
        if not upload.get('ok'):
            return 'upload_failed', upload.get('reason', 'Moodle file picker rejected upload'), state
        wait_draft(driver, filename)
    clicked = run_js(driver, 'click_action.js', {'action': 'save'})
    if not clicked.get('ok'):
        return 'save_failed', clicked.get('reason', 'Save button unavailable'), state

    state = wait_state(driver, lambda current:
                       (not current['save'] and bool(current['status'])) or bool(current['errors']))
    if state['errors']:
        return 'save_failed', '; '.join(state['errors']), state
    if not file_visible(state, filename):
        return 'saved_unverified', 'Saved page does not show the uploaded filename', state
    if submitted(state):
        return 'submitted', 'Filename and submitted status verified', state
    if not state['submit']:
        return 'draft_not_submitted', 'File saved as draft; no final submit button found', state

    clicked = run_js(driver, 'click_action.js', {'action': 'submit'})
    if not clicked.get('ok'):
        return 'draft_not_submitted', clicked.get('reason', 'Submit button unavailable'), state
    state = wait_state(driver, lambda current: submitted(current) or current['continue'] or
                       bool(current['errors']))
    if state['errors']:
        return 'submit_failed', '; '.join(state['errors']), state
    if state['continue']:
        clicked = run_js(driver, 'click_action.js', {
            'action': 'continue', 'confirm_original_work': confirm_original_work,
        })
        if not clicked.get('ok'):
            return 'confirmation_required', clicked.get('reason', 'Manual confirmation required'), state
        state = wait_state(driver, lambda current: submitted(current) or bool(current['errors']))
    if state['errors']:
        return 'submit_failed', '; '.join(state['errors']), state
    if submitted(state) and file_visible(state, filename):
        return 'submitted', 'Filename and submitted status verified', state
    return 'submitted_unverified', 'Submission status or uploaded filename could not be verified', state


def write_report(path, report):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--course-id', type=int, required=True)
    parser.add_argument('--dir', type=Path, default=ROOT / 'homework')
    parser.add_argument('--base-url')
    parser.add_argument('--browser', default='auto')
    parser.add_argument('--cdp-port', type=int, default=9222)
    parser.add_argument('--webdriver-url')
    parser.add_argument('--tab')
    parser.add_argument('--only', help='Comma-separated assignment IDs')
    parser.add_argument('--inspect', action='store_true', help='Check website state without uploading')
    parser.add_argument('--submit', action='store_true', help='Upload and submit all ready assignment files')
    parser.add_argument('--confirm-original-work', action='store_true',
                        help='Accept Moodle original-work declaration when final submission asks for it')
    parser.add_argument('--out', type=Path, default=ROOT / 'homework_upload_results.json')
    args = parser.parse_args()
    if args.inspect and args.submit:
        parser.error('--inspect and --submit cannot be combined')
    if args.confirm_original_work and not args.submit:
        parser.error('--confirm-original-work requires --submit')
    selected = {value.strip() for value in args.only.split(',')} if args.only else None
    if selected and ('' in selected or any(not value.isdigit() for value in selected)):
        parser.error('--only must contain comma-separated numeric assignment IDs')
    directory = args.dir.resolve()
    items = scan_files(directory, selected)
    report = {'course_id': args.course_id,
              'mode': 'submit' if args.submit else 'inspect' if args.inspect else 'preview',
              'generated_at_utc': datetime.now(timezone.utc).isoformat(),
              'directory': str(directory), 'items': items}
    write_report(args.out, report)
    ready = [item for item in items if item['status'] == 'ready']
    if not items:
        print(f'No assignment files found in {directory}')
        return 1
    if not args.inspect and not args.submit:
        for item in items:
            print(f"{item['id'] or '-'}  {item['file']}  {item['bytes']} bytes  {item['status']}")
        print(f'Preview only. Report: {args.out}')
        return 1 if any(item['status'] != 'ready' for item in items) else 0
    if not ready:
        print(f'No valid assignment files to inspect or upload. Report: {args.out}')
        return 1

    driver = create_driver(args.browser, args.cdp_port, args.webdriver_url, args.tab)
    address = urlparse(args.base_url or driver.url())
    if address.scheme not in ('http', 'https') or not address.netloc:
        raise ValueError('Provide --base-url or select an authenticated CloudCampus tab')
    base = f'{address.scheme}://{address.netloc}'
    driver.new_tab(f'{base}/mod/assign/index.php?id={args.course_id}')
    try:
        driver.wait_for('Boolean(document.querySelector("#region-main, main"))')
        if not driver.eval_js('location.pathname.includes("/mod/assign/index.php")'):
            raise RuntimeError('Assignment index unavailable; check login and course access')
        assignments = {item['id']: item for item in run_js(driver, 'assignment_index.js')}
        if not assignments:
            raise RuntimeError('No assignments found in the course index')
        for item in ready:
            assignment = assignments.get(item['id'])
            if not assignment:
                item.update(status='not_in_course', detail='ID is absent from this course assignment index')
            else:
                item['url'] = assignment['url']
                item['title'] = assignment['title']
                try:
                    if args.inspect:
                        driver.navigate(assignment['url'])
                        state = run_js(driver, 'page_state.js')
                        upload_available = None
                        if no_submission(state) and not state['file_names']:
                            driver.navigate(f"{assignment['url']}&action=editsubmission")
                            editor = run_js(driver, 'page_state.js')
                            upload_available = editor['file_picker']
                            item['allowed_extensions'] = editor.get('allowed_extensions', [])
                            item['upload_constraints'] = editor.get('upload_constraints', '')
                        if submitted(state):
                            if file_visible(state, item['file']):
                                status, detail = 'skipped_submitted', 'Matching file already submitted'
                            else:
                                status, detail = 'submitted_different_file', 'Different file already submitted'
                        elif state['file_names'] or not no_submission(state):
                            status, detail = 'skipped_existing', 'Existing submission needs review'
                        elif upload_available:
                            allowed = item['allowed_extensions']
                            if allowed and Path(item['file']).suffix.lower() not in allowed:
                                status, detail = 'type_not_allowed', f'Allowed extensions: {", ".join(allowed)}'
                            else:
                                status, detail = 'inspected', 'File upload available; no upload performed'
                        else:
                            status, detail = 'upload_unavailable', 'File upload not available in editor'
                        item.update(status=status, detail=detail,
                                    submission_status=state['status'],
                                    existing_files=state['file_names'],
                                    upload_available=upload_available)
                    else:
                        status, detail, state = process_file(
                            driver, assignment, item, directory, args.confirm_original_work)
                        item.update(status=status, detail=detail,
                                    submission_status=state['status'],
                                    visible_files=state['file_names'])
                except Exception as exc:
                    item.update(status='failed', detail=str(exc))
            write_report(args.out, report)
            print(f"{item['id']}  {item['file']}  {item['status']}  {item['detail']}")
    finally:
        driver.close_tab()
    good = {'inspected', 'skipped_submitted'} if args.inspect else {'submitted', 'skipped_submitted'}
    return 1 if any(item['status'] not in good for item in items) else 0


if __name__ == '__main__':
    raise SystemExit(main())
