async data => {
  const ins=H5P.instances[0], endpoint=H5PIntegration?.ajax?.xAPIResult;
  const report=ins?.getXAPIData?.();
  const contextId=new URL(location.href).searchParams.get('id');
  if(!endpoint || !report || !contextId)return {ok:false,reason:'xAPI result endpoint or activity report unavailable'};
  const form=new URLSearchParams({contextId,xAPIResult:JSON.stringify(report)});
  const response=await fetch(endpoint,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:form});
  const body=await response.text();
  return {ok:response.ok && !/"error"\s*:\s*true/i.test(body),status:response.status,response:body.slice(0,500)};
}
