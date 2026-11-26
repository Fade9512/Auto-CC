() => [...document.querySelectorAll('.courseindex-section[data-id]')].map(section => ({
  id: section.dataset.id,
  title: section.querySelector('.courseindex-sectionname')?.textContent.trim() ||
    section.querySelector('.courseindex-section-title')?.textContent.trim().replace(/\s+/g, ' ') || '',
  items: [...section.querySelectorAll('.courseindex-item a[href*="/mod/"]')].map(link => ({
    title: link.textContent.trim().replace(/\s+/g, ' '),
    url: link.href,
    type: (link.href.match(/\/mod\/([^/]+)/) || [])[1] || ''
  }))
}))
