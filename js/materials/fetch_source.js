async data => {
  const url = new URL(data.url, location.href);
  if (url.origin !== location.origin) return {kind: 'external', url: url.href};
  const response = await fetch(url.href, {credentials: 'same-origin', redirect: 'follow'});
  if (!response.ok) return {kind: 'error', url: url.href, error: `HTTP ${response.status}`};
  const mime = (response.headers.get('content-type') || '').split(';')[0].trim().toLowerCase();
  const disposition = response.headers.get('content-disposition') || '';
  const finalUrl = response.url;
  if (mime === 'text/html' || mime === 'application/xhtml+xml') {
    const html = await response.text();
    const doc = new DOMParser().parseFromString(html, 'text/html');
    if (doc.querySelector('form#login, #loginform')) {
      return {kind: 'error', url: url.href, error: 'Login required'};
    }
    const root = doc.querySelector('#region-main, main') || doc.body;
    const links = [...root.querySelectorAll('a[href], iframe[src], object[data]')]
      .map(node => ({title: node.textContent.trim().replace(/\s+/g, ' '),
        url: new URL(node.getAttribute('href') || node.getAttribute('src') || node.getAttribute('data'), finalUrl).href}));
    return {kind: 'html', url: finalUrl, mime, text: root.textContent.replace(/\s+/g, ' ').trim(), links};
  }
  const length = Number(response.headers.get('content-length') || 0);
  if (length > data.max_bytes) return {kind: 'too_large', url: finalUrl, mime, length};
  const bytes = new Uint8Array(await response.arrayBuffer());
  if (bytes.length > data.max_bytes) return {kind: 'too_large', url: finalUrl, mime, length: bytes.length};
  let binary = '';
  for (let i = 0; i < bytes.length; i += 32768) {
    binary += String.fromCharCode(...bytes.subarray(i, i + 32768));
  }
  return {kind: 'binary', url: finalUrl, mime, disposition,
    length: bytes.length, base64: btoa(binary)};
}
