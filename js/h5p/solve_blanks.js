data => {
  const ins=H5P.instances[0];
  const source=ins.params?.questions || [];
  const answers=source.flatMap(q=>[...String(typeof q==='string'?q:q.text || '').matchAll(/\*([^*]+)\*/g)].map(m=>m[1].replace(/<[^>]*>/g,'').split('/')[0].trim()));
  const inputs=[...document.querySelectorAll('.h5p-text-input')];
  if(answers.length!==inputs.length) return {ok:false,reason:`Found ${answers.length} answers for ${inputs.length} fields`};
  const setter=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;
  inputs.forEach((input,i)=>{setter.call(input,answers[i]);for(const name of ['input','keyup','change','blur']) input.dispatchEvent(new Event(name,{bubbles:true}));});
  document.querySelector('.h5p-question-check-answer')?.click();
  return {ok:true,filled:answers.length};
}
