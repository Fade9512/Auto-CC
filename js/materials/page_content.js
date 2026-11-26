() => {
  const root = document.querySelector('#region-main, main') || document.body;
  const intro = root.querySelector('#intro, .activity-description .no-overflow, .activity-description, .mod_introbox');
  const content = location.pathname.includes('/mod/assign/') ? intro : root;
  return {
    url: location.href,
    text: content?.innerText.trim() || '',
    links: [...(content?.querySelectorAll('a[href]') || [])].map(link => ({
      title: link.textContent.trim().replace(/\s+/g, ' '), url: link.href
    }))
  };
}
