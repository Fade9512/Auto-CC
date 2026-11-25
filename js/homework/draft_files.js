async () => {
  const input = document.querySelector('input[name*="files_filemanager"]');
  const itemid = input?.value;
  const sesskey = window.M?.cfg?.sesskey;
  if (!itemid || !sesskey) return {ok: false, reason: 'Draft item ID or session key unavailable'};
  const url = `/repository/draftfiles_ajax.php?action=list&itemid=${encodeURIComponent(itemid)}&sesskey=${encodeURIComponent(sesskey)}&filepath=%2F`;
  const response = await fetch(url, {credentials: 'same-origin'});
  const body = await response.json();
  if (!response.ok) return {ok: false, reason: `Draft listing HTTP ${response.status}`};
  const files = body.list || body;
  return {ok: true, names: Array.isArray(files) ? files.map(item => item.filename || item.name).filter(Boolean) : []};
}
