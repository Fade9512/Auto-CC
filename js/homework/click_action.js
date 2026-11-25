data => {
  const main = document.querySelector('#region-main, main') || document.body;
  const patterns = {
    save: /^(Save changes|保存更改)$/i,
    submit: /^(Submit assignment|提交作业)$/i,
    continue: /^(Continue|Confirm|继续|确认)$/i
  };
  if (!patterns[data.action]) return {ok: false, reason: 'Unknown action'};
  if (data.action === 'continue') {
    const declaration = main.querySelector('input[type="checkbox"][name*="submissionstatement"], #id_submissionstatement');
    if (declaration && !data.confirm_original_work) {
      return {ok: false, reason: 'Original-work declaration requires explicit confirmation'};
    }
    if (declaration) {
      declaration.checked = true;
      declaration.dispatchEvent(new Event('change', {bubbles: true}));
    }
  }
  const button = [...main.querySelectorAll('button,input[type="submit"],a')]
    .find(node => patterns[data.action].test((node.textContent || node.value || '').trim()));
  if (!button) return {ok: false, reason: `${data.action} button unavailable`};
  button.click();
  return {ok: true};
}
