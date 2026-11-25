async data => {
  const ins=H5P.instances[0], target=(ins.params?.paragraphs || []).map(x=>typeof x==='string'?x:x.text || '');
  const content=ins.content;
  if(!content?.getDraggables || !content?.handleDraggableMoved) return {ok:false,reason:'Sort API unavailable'};
  for(let i=0;i<target.length;i++) {
    let current=content.getDraggables();
    let position=[...current].findIndex((el,j)=>j>=i && el.textContent.trim()===target[i].replace(/<[^>]*>/g,'').trim());
    if(position<0) return {ok:false,reason:`Paragraph ${i+1} unmatched`};
    while(position>i) {content.handleDraggableMoved(current[position],'up');await new Promise(r=>setTimeout(r,1050));position--;current=content.getDraggables();}
  }
  document.querySelector('.h5p-question-check-answer')?.click();
  return {ok:true,ordered:target.length};
}
