async data => {
  const waitFor = async (selector, count = 60) => {
    for (let i = 0; i < count; i++) {
      const found = document.querySelector(selector);
      if (found) return found;
      await new Promise(resolve => setTimeout(resolve, 150));
    }
    return null;
  };
  const add = document.querySelector('form .fp-btn-add a');
  if (!add) return {ok: false, reason: 'Assignment file picker unavailable'};
  add.click();
  await waitFor('.fp-repo a, .fp-repo-name');
  const uploadChoice = [...document.querySelectorAll('.fp-repo a, .fp-repo-name')]
    .find(node => /Upload a file|上传文件/i.test(node.textContent));
  if (uploadChoice) uploadChoice.click();
  const input = await waitFor('input[name="repo_upload_file"]');
  if (!input) return {ok: false, reason: 'Upload input unavailable'};
  const bytes = Uint8Array.from(atob(data.base64), char => char.charCodeAt(0));
  const file = new File([bytes], data.name, {type: data.mime});
  const transfer = new DataTransfer();
  transfer.items.add(file);
  input.files = transfer.files;
  input.dispatchEvent(new Event('change', {bubbles: true}));
  const upload = [...document.querySelectorAll('button,input[type="submit"]')]
    .find(node => /Upload this file|上传此文件/i.test(node.textContent || node.value || ''));
  if (!upload) return {ok: false, reason: 'Upload button unavailable'};
  upload.click();
  return {ok: true};
}
