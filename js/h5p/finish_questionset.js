data => {
  const ins=H5P.instances[0],score=ins.getScore?.(),max=ins.getMaxScore?.();
  if(!ins.contentId || !Number.isFinite(score) || !Number.isFinite(max) || score!==max || !max)return {ok:false,reason:'QuestionSet score is not complete'};
  H5P.opened ||= {};H5P.opened[ins.contentId] ||= new Date();
  H5P.setFinished(ins.contentId,score,max);
  return {ok:true,score,max,contentId:ins.contentId};
}
