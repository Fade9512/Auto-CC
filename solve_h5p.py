"""Standalone H5P runner for an already authenticated Moodle browser session."""

import argparse
import json
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from browser import create_driver


HERE = Path(__file__).resolve().parent
RECIPES = {
    'DragText': 'solve_dragtext.js',
    'Blanks': 'solve_blanks.js',
    'FindTheWords': 'solve_words.js',
    'SortParagraphs': 'solve_sort.js',
    'QuestionSet': 'solve_questionset.js',
    'Flashcards': 'solve_flashcards.js',
    'InteractiveBook': 'solve_book.js',
}


def activity_id(url):
    return parse_qs(urlparse(url).query).get('id', [''])[0]


def open_page(driver, url):
    driver.navigate(url)
    driver.wait_for(
        f'location.href.startsWith({json.dumps(url)}) && '
        'Boolean(document.querySelector("main, #region-main"))'
    )


def run_js(driver, name, data=None, frame=False):
    code = (HERE / 'js' / 'h5p' / name).read_text(encoding='utf8')
    expression = f'(({code})({json.dumps(data, ensure_ascii=False)}))'
    if frame:
        expression = (
            'document.querySelector("iframe").contentWindow.eval('
            f'{json.dumps(expression, ensure_ascii=False)})'
        )
    return driver.eval_js(expression)


def eval_h5p(driver, expression):
    return driver.eval_js(
        'document.querySelector("iframe").contentWindow.eval('
        f'{json.dumps(expression)})'
    )


def discover_activities(driver, base_url, course_id):
    open_page(driver, f'{base_url}/course/view.php?id={course_id}')
    driver.wait_for('document.querySelectorAll(".courseindex-section").length > 0')
    return driver.eval_js("""[...document.querySelectorAll('a[href*="/mod/hvp/view.php"], a[href*="/mod/h5pactivity/view.php"]')]
      .map(a => ({title:a.textContent.trim(),url:a.href,type:a.href.includes('/mod/h5pactivity/')?'h5pactivity':'hvp'}))
      .filter((item,index,all) => all.findIndex(other => other.url === item.url) === index)""")


def activities_from_inventory(path):
    inventory = json.loads(Path(path).read_text(encoding='utf8'))
    return [
        item for section in inventory['sections'] for item in section['items']
        if item['type'] in ('hvp', 'h5pactivity')
    ]


def grade_percentages(driver, base_url, course_id):
    open_page(driver, f'{base_url}/grade/report/user/index.php?id={course_id}')
    rows = driver.eval_js("""[...document.querySelectorAll('tr')].map(row => {
      const link = row.querySelector('a[href*="/mod/hvp/view.php"], a[href*="/mod/h5pactivity/view.php"]');
      return link && {url:link.href, cells:[...row.querySelectorAll('th,td')].map(cell => cell.textContent.trim())};
    }).filter(Boolean)""")
    return {
        activity_id(row['url']): row['cells'][-3] if len(row['cells']) >= 3 else '-'
        for row in rows
    }


def inspect_activity(driver, item):
    open_page(driver, item['url'])
    if item['type'] == 'h5pactivity':
        driver.wait_for(
            'Boolean(document.querySelector("iframe.h5p-player")?.contentDocument?'
            '.querySelector("iframe")?.contentDocument?.defaultView?.H5P?.instances?.length)'
        )
        return driver.eval_js("""(() => {
          const doc = document.querySelector('iframe.h5p-player').contentDocument.querySelector('iframe').contentDocument;
          const instance = doc.defaultView.H5P.instances[0];
          return {library:instance.libraryInfo.machineName, score:instance.getScore?.() ?? null, maxScore:instance.getMaxScore?.() ?? null};
        })()""")
    driver.wait_for(
        'Boolean(document.querySelector("iframe")?.contentWindow?.H5P?.instances?.length)'
    )
    return run_js(driver, 'page_state.js', frame=True)


def solve_activity(driver, item, no_fix_books):
    record = {'id': activity_id(item['url']), 'title': item['title'], 'url': item['url'], 'steps': []}
    try:
        open_page(driver, item['url'])
        if item['type'] == 'h5pactivity':
            driver.wait_for(
                'Boolean(document.querySelector("iframe.h5p-player")?.contentDocument?'
                '.querySelector("iframe")?.contentDocument?.defaultView?.H5P?.instances?.length)'
            )
            driver.eval_js(
                'document.querySelector("iframe.h5p-player").contentDocument'
                '.querySelector("iframe").contentWindow.eval("H5P.instances[0].resetTask()")'
            )
            for _ in range(60):
                step = run_js(driver, 'solve_activity.js')
                record['steps'].append(step)
                if not step['ok'] or step.get('action') == 'Submit Report':
                    break
                time.sleep(.4)
            if not record['steps'] or record['steps'][-1].get('action') != 'Submit Report':
                record['error'] = 'H5P activity report was not submitted'
            return record

        driver.wait_for(
            'Boolean(document.querySelector("iframe")?.contentWindow?.H5P?.instances?.length)'
        )
        library = run_js(driver, 'ready.js', frame=True)['library']
        record['library'] = library
        recipe = next((filename for key, filename in RECIPES.items() if key in library), None)
        if not recipe:
            raise RuntimeError(f'Unsupported H5P library: {library}')
        limit = 80 if 'InteractiveBook' in library or 'QuestionSet' in library else 30 if 'Flashcards' in library else 1
        for _ in range(limit):
            step = run_js(driver, recipe, frame=True)
            record['steps'].append(step)
            if not step['ok'] or step.get('advanced') is False:
                break
            if 'Flashcards' in library and step['index'] + 1 >= step['total']:
                eval_h5p(driver, "document.querySelector('.h5p-show-results-label')?.click()")
                record['xapi'] = run_js(driver, 'record_result.js', frame=True)
                break
            time.sleep(.5)

        if not record['steps']:
            raise RuntimeError('H5P solver performed no steps')
        if 'InteractiveBook' in library and not no_fix_books and record['steps'][-1].get('advanced') is False:
            record['completion'] = run_js(driver, 'finish_ib.js', frame=True)
        if 'QuestionSet' in library and record['steps'][-1].get('ok'):
            record['completion'] = run_js(driver, 'finish_questionset.js', frame=True)
            record['xapi'] = run_js(driver, 'record_result.js', frame=True)
        record['state'] = run_js(driver, 'page_state.js', frame=True)
        score, maximum = record['state']['score'], record['state']['maxScore']
        if maximum and score != maximum:
            record['error'] = f'Incomplete score: {score}/{maximum}'
        if any(step.get('ok') is False for step in record['steps']):
            record['error'] = record['steps'][-1].get('reason', 'H5P step failed')
        if any(record.get(key, {}).get('ok') is False for key in ('completion', 'xapi')):
            record['error'] = 'Completion or xAPI result failed'
    except Exception as exc:
        record['error'] = str(exc)
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--course-id', type=int, required=True)
    parser.add_argument('--base-url', help='Moodle site root; defaults to selected tab origin')
    parser.add_argument('--browser', default=None,
                        choices=['auto','edge','safari','chrome','brave','arc','opera','vivaldi','chromium','cdp','webdriver'])
    parser.add_argument('--cdp-port', type=int, default=9222)
    parser.add_argument('--webdriver-url')
    parser.add_argument('--tab', help='Existing CDP target ID or WebDriver window handle')
    parser.add_argument('--from-scan', help='Optional inventory.json from the larger project')
    parser.add_argument('--only', help='Comma-separated Moodle activity IDs')
    parser.add_argument('--inspect', action='store_true', help='Read activity types and scores without answering')
    parser.add_argument('--redo', action='store_true', help='Include activities already at full credit in the gradebook')
    parser.add_argument('--no-fix-books', action='store_true', help='Skip InteractiveBook completion scoring')
    parser.add_argument('--out', default='h5p_results.json')
    args = parser.parse_args()

    driver = create_driver(args.browser, args.cdp_port, args.webdriver_url, args.tab)
    address = args.base_url or driver.url()
    parsed = urlparse(address)
    if parsed.scheme not in ('http', 'https') or not parsed.netloc:
        parser.error('Supply --base-url or select an authenticated Moodle tab')
    base_url = f'{parsed.scheme}://{parsed.netloc}'
    results = []
    try:
        driver.new_tab(base_url + '/')
        items = activities_from_inventory(args.from_scan) if args.from_scan else discover_activities(driver, base_url, args.course_id)
        if args.only:
            selected = set(args.only.split(','))
            items = [item for item in items if activity_id(item['url']) in selected]
        if not items:
            raise RuntimeError('No matching H5P activities found')
        grades = grade_percentages(driver, base_url, args.course_id)
        for item in items:
            identifier = activity_id(item['url'])
            grade = grades.get(identifier, '-')
            if args.inspect:
                try:
                    result = {'id':identifier, 'title':item['title'], 'url':item['url'],
                              'gradebook':grade, **inspect_activity(driver, item)}
                except Exception as exc:
                    result = {'id':identifier, 'title':item['title'], 'error':str(exc)}
            elif '100.00' in grade and not args.redo:
                result = {'id':identifier, 'title':item['title'], 'gradebook':grade, 'status':'skipped_full_credit'}
            else:
                result = solve_activity(driver, item, args.no_fix_books)
                result['gradebook_before'] = grade
            results.append(result)
            print(f"{identifier} {result.get('status', result.get('error', 'OK'))} {item['title']}", flush=True)
    finally:
        driver.close_tab()

    output = {'course_id':args.course_id, 'base_url':base_url,
              'mode':'inspect' if args.inspect else 'solve', 'activities':results}
    target = Path(args.out)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding='utf8')
    print(target.resolve())
    return 1 if any('error' in result for result in results) else 0


if __name__ == '__main__':
    raise SystemExit(main())
