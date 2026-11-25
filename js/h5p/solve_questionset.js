async data => {
  const ins=H5P.instances[0];
  const content=H5PIntegration.contents['cid-'+ins.contentId];
  if(!content?.jsonContent)return {ok:false,reason:'QuestionSet content missing'};
  const plans=JSON.parse(content.jsonContent).questions || [];
  const questions=ins.getQuestions();
  const roots=[...document.querySelectorAll('.h5p-question')];
  const usedRoots=new Set();
  const plain=html=>{const node=document.createElement('div');node.innerHTML=html || '';return node.textContent.replace(/\s+/g,' ').trim();};
  const tasks=[];
  for(const q of questions){
    const plan=plans.find(x=>x.subContentId===q.subContentId);
    if(!plan)return {ok:false,reason:'Question content ID unmatched'};
    const type=q.libraryInfo?.machineName || '';
    const prompt=plain(plan.params?.question || plan.params?.taskDescription || '');
    const ownRoot=q.$content?.[0]?.closest('.h5p-question');
    const root=ownRoot || roots.find(x=>!usedRoots.has(x) && plain(x.querySelector('.h5p-question-introduction')?.innerHTML)===prompt) || (plans.length===roots.length ? roots[plans.indexOf(plan)] : null);
    if(!root)return {ok:false,reason:`Question root unmatched: ${type}`};
    usedRoots.add(root);
    if(/TrueFalse/.test(type)){
      const correct=String(plan.params.correct).toLowerCase()==='true'?'True':'False';
      const choice=[...root.querySelectorAll('.h5p-true-false-answer')].find(x=>x.textContent.trim().startsWith(correct));
      if(!choice)return {ok:false,reason:'TrueFalse choice missing'};
      tasks.push({q,root,choices:[choice]});
    } else if(/MultiChoice/.test(type)){
      const wanted=(plan.params.answers || []).filter(x=>x.correct).map(x=>plain(x.text));
      const choices=wanted.map(text=>[...root.querySelectorAll('.h5p-answer')].find(x=>plain(x.querySelector('.h5p-alternative-inner')?.innerHTML)===text));
      if(!choices.length || choices.some(x=>!x))return {ok:false,reason:'MultiChoice answer missing'};
      tasks.push({q,root,choices});
    } else if(/DragText/.test(type)){
      const pairs=(q.droppables || []).map(slot=>({slot,word:(q.draggables || []).find(x=>String(x.text).trim()===String(slot.text).trim())}));
      if(!pairs.length || pairs.some(x=>!x.word))return {ok:false,reason:'Nested DragText answer missing'};
      tasks.push({q,root,pairs});
    } else if(/Blanks/.test(type)){
      const answers=(plan.params.questions || []).flatMap(x=>[...String(typeof x==='string'?x:x.text || '').matchAll(/\*([^*]+)\*/g)].map(m=>m[1].replace(/<[^>]*>/g,'').split('/')[0].trim()));
      const inputs=[...root.querySelectorAll('.h5p-text-input')];
      if(!answers.length || answers.length!==inputs.length)return {ok:false,reason:'Nested Blanks answer count mismatch'};
      tasks.push({q,root,answers,inputs});
    } else if(/Essay/.test(type)){
      const sample=plan.params.solution?.sample;
      const input=root.querySelector('textarea');
      if(!sample || !input)return {ok:false,reason:'Essay sample missing'};
      tasks.push({q,root,sample:plain(sample.replace(/<\/(?:div|p)>/gi,' ')),input});
    } else return {ok:false,reason:`Unsupported child: ${type}`};
  }
  for(const task of tasks){
    if(task.choices)task.choices.forEach(x=>x.click());
    if(task.pairs){const used=new Set();for(const pair of task.pairs){const word=(task.q.draggables || []).find(x=>!used.has(x) && String(x.text).trim()===String(pair.slot.text).trim());if(!word)return {ok:false,reason:'Duplicate drag answer missing'};task.q.drop(word,pair.slot);used.add(word);}}
    if(task.inputs){const setter=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;task.inputs.forEach((input,i)=>{setter.call(input,task.answers[i]);input.dispatchEvent(new Event('input',{bubbles:true}));input.dispatchEvent(new Event('change',{bubbles:true}));});}
    if(task.input){task.input.value=task.sample;task.input.dispatchEvent(new Event('input',{bubbles:true}));}
    task.root.querySelector('.h5p-question-check-answer')?.click();
    task.q.showButton?.('next');
    task.root.querySelector('.h5p-question-next')?.click();
    await new Promise(resolve=>setTimeout(resolve,200));
  }
  const details=tasks.map(task=>({question:task.root.querySelector('.h5p-question-introduction')?.textContent.trim().slice(0,120),score:task.q.getScore?.(),max:task.q.getMaxScore?.(),selected:[...task.root.querySelectorAll('[aria-checked="true"]')].map(x=>x.textContent.trim().slice(0,80))}));
  const score=ins.getScore(),max=ins.getMaxScore();
  if(score===max){questions[questions.length-1]?.showButton?.('finish');document.querySelector('.h5p-question-finish')?.click();}
  return {ok:score===max,advanced:false,answered:tasks.length,score,max,details};
}
