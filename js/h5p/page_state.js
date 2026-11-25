data => {
  const ins=window.H5P?.instances?.[0];
  return {library:ins?.libraryInfo?.machineName || '', score:ins?.getScore?.() ?? null, maxScore:ins?.getMaxScore?.() ?? null, text:document.body.textContent.slice(-2000)};
}
