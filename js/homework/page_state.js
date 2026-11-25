() => {
  const main = document.querySelector('#region-main, main') || document.body;
  const rows = [...main.querySelectorAll('tr')];
  const row = label => rows.find(item =>
    new RegExp('^(?:' + label + ')$', 'i').test(item.querySelector('th,td')?.textContent.trim() || ''));
  const statusRow = row('Submission status|提交状态');
  const statusCells = statusRow ? [...statusRow.querySelectorAll('th,td')] : [];
  const fileRow = row('File submissions|文件提交');
  const buttons = [...main.querySelectorAll('button,input[type="submit"],a')];
  const button = label => buttons.find(item =>
    new RegExp('^' + label + '$', 'i').test((item.textContent || item.value || '').trim()));
  const manager = main.querySelector('form .fp-btn-add a');
  const allowedExtensions = [...main.querySelectorAll('.form-filetypes-descriptions small')]
    .flatMap(node => node.textContent.match(/\.[a-z0-9]+/gi) || [])
    .map(value => value.toLowerCase());
  const restrictions = main.querySelector('.fp-restrictions')?.innerText.trim() || '';
  const errors = [...main.querySelectorAll('.error, .alert-danger, .invalid-feedback')]
    .map(node => node.textContent.trim()).filter(Boolean);
  return {
    url: location.href,
    status: statusCells[1]?.textContent.trim().replace(/\s+/g, ' ') || '',
    file_names: fileRow ? [...fileRow.querySelectorAll('a')].map(a => a.textContent.trim()).filter(Boolean) : [],
    file_row_text: fileRow?.textContent.trim().replace(/\s+/g, ' ') || '',
    file_picker: !!manager,
    allowed_extensions: [...new Set(allowedExtensions)],
    upload_constraints: restrictions,
    save: !!button('Save changes|保存更改'),
    submit: !!button('Submit assignment|提交作业'),
    continue: !!button('Continue|Confirm|继续|确认'),
    declaration: !!main.querySelector('input[type="checkbox"][name*="submissionstatement"], #id_submissionstatement'),
    errors
  };
}
