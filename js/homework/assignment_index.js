() => [...document.querySelectorAll('tr')].map(row => {
  const link = row.querySelector('a[href*="/mod/assign/view.php"]');
  const id = link && new URL(link.href).searchParams.get('id');
  return id && {id, title: link.textContent.trim(), url: link.href};
}).filter(Boolean)
