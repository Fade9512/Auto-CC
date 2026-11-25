data => {
  const ins=H5P.instances[0], cards=ins.options?.cards || [];
  const current=ins.$current?.[0] || document.querySelector('.h5p-card.h5p-current');
  const input=current?.querySelector('.h5p-textinput'), button=current?.querySelector('.h5p-check-button');
  if(!input || !button) return {ok:false,reason:'Flashcard controls unavailable'};
  const clue=current.querySelector('.h5p-imagetext')?.textContent.trim();
  const index=Number(ins.$progress?.text().match(/\d+/)?.[0] || 1)-1;
  const card=cards.find(x=>x.text?.trim()===clue);
  if(!card) return {ok:false,reason:'Card data unavailable'};
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(input,String(card.answer || ''));
  input.dispatchEvent(new Event('input',{bubbles:true}));button.click();
  if(index+1<cards.length)ins.$nextButton?.click();
  return {ok:true,index,total:cards.length};
}
