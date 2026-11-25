data => {
  const ins=H5P.instances[0], contentId=ins.contentId;
  if(!contentId || !H5P.setFinished) return {ok:false,reason:'Book completion API unavailable'};
  H5P.opened ||= {};H5P.opened[contentId]=new Date();
  H5P.setFinished(contentId,1,1);
  return {ok:true,contentId,completion:'read'};
}
