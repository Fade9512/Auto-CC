data => {
  const ins=H5P.instances[0], next=document.querySelector('.h5p-interactive-book-status-arrow.next');
  if(next && !next.hasAttribute('disabled') && !next.classList.contains('disabled')) {next.click();return {ok:true,advanced:true};}
  if(ins?.activeChapter!==undefined) ins.setChapterRead?.(ins.activeChapter,true);
  return {ok:true,advanced:false};
}
