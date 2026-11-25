data => {
  const ins=H5P.instances[0], used=new Set();
  for(const slot of ins.droppables || []) {
    const target=String(slot.text || slot.getText?.() || '').trim();
    const word=(ins.draggables || []).find(x=>!used.has(x) && String(x.text || x.getText?.() || '').trim()===target);
    if(!word) return {ok:false,reason:`No draggable for ${target}`};
    ins.drop(word,slot); used.add(word);
  }
  document.querySelector('.h5p-question-check-answer')?.click();
  return {ok:true,placed:used.size};
}
