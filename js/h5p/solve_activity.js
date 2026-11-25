data => {
  const outer=document.querySelector('iframe.h5p-player');
  const doc=outer?.contentDocument?.querySelector('iframe')?.contentDocument || outer?.contentDocument;
  if(!doc)return {ok:false,reason:'H5P player unavailable'};
  const visible=element=>{
    const rect=element.getBoundingClientRect();
    return rect.width>0 && rect.height>0;
  };
  const book=doc.defaultView?.H5P?.instances?.[0];
  const chapter=book?.chapters?.[book.activeChapter];
  const sets=[...doc.querySelectorAll('.h5p-single-choice-set')].filter(visible);
  const tasks=(chapter?.sections || []).filter(section=>section.instance?.libraryInfo?.machineName==='H5P.SingleChoiceSet');
  for(const section of tasks){
    const task=section.instance;
    if(!task.__ccReset && task.currentIndex>0 && task.getScore()<task.getMaxScore()){
      task.resetTask();task.__ccReset=true;
      return {ok:true,action:'Reset incomplete exercise'};
    }
    task.__ccReset=true;
  }
  const read=[...doc.querySelectorAll('button')].find(x=>x.textContent.trim()==='Read' && visible(x));
  if(read){read.click();return {ok:true,action:'Read'};}
  const choices=[...doc.querySelectorAll('.h5p-sc-is-correct')].filter(x=>{
    if(x.classList.contains('h5p-sc-selected') || !visible(x))return false;
    const slide=x.closest('.h5p-sc-slide'),wrapper=x.closest('.h5p-sc-set-wrapper');
    if(!slide || !wrapper || !visible(wrapper))return false;
    const s=slide.getBoundingClientRect(),w=wrapper.getBoundingClientRect();
    return s.left < w.right && s.right > w.left;
  });
  if(choices.length){
    const choice=choices[0],index=sets.indexOf(choice.closest('.h5p-single-choice-set'));
    const task=tasks[index]?.instance;
    const before=task?.currentIndex;
    choice.click();
    const afterClick=task?.currentIndex;
    if(task?.next && afterClick===before && task.currentIndex<task.$slides.length-1)task.next();
    return {ok:true,action:'single choice',section:index,before,afterClick,after:task?.currentIndex,score:task?.getScore?.(),max:task?.getMaxScore?.()};
  }
  for(const task of tasks){
    const ins=task.instance;
    const slide=ins.$slides?.[ins.currentIndex];
    if((slide?.[0] || slide)?.querySelector?.('.h5p-sc-selected') && ins.currentIndex<ins.$slides.length-1){ins.next();return {ok:true,action:'Next question'};}
  }
  const pending=(chapter?.sections || []).filter(section=>section.instance?.getMaxScore?.()>0 && section.instance.getScore()<section.instance.getMaxScore());
  if(pending.length)return {ok:true,action:'Wait for exercise',pending:pending.map(x=>({score:x.instance.getScore(),max:x.instance.getMaxScore()}))};
  const submit=[...doc.querySelectorAll('button')].find(x=>/Submit Report/i.test(x.textContent) && visible(x));
  if(submit){
    const score=book?.getScore?.(),max=book?.getMaxScore?.();
    if(score!==max)return {ok:false,reason:`Incomplete book score ${score}/${max}`};
    submit.click();return {ok:true,action:'Submit Report',score,max};
  }
  const next=[...doc.querySelectorAll('.h5p-interactive-book-status-arrow.next')].find(x=>visible(x) && !x.disabled && !x.classList.contains('disabled'));
  if(next){next.click();return {ok:true,action:'Next page'};}
  return {ok:false,reason:'No active exercise, next page or report control'};
}
