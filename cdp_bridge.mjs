// One request per process. Native WebSocket is available in Node 20+.
const input = JSON.parse(await new Promise(resolve => {
  let value = '';
  process.stdin.setEncoding('utf8');
  process.stdin.on('data', chunk => value += chunk);
  process.stdin.on('end', () => resolve(value));
}));
const port = input.port || 9222;
const base = `http://127.0.0.1:${port}`;
const send = async (socketUrl, method, params = {}) => {
  const ws = new WebSocket(socketUrl);
  await new Promise((resolve, reject) => {
    ws.addEventListener('open', resolve, {once:true});
    ws.addEventListener('error', reject, {once:true});
  });
  const result = await new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error('CDP timeout')), 20000);
    ws.addEventListener('message', event => {
      const message = JSON.parse(event.data);
      if (message.id !== 1) return;
      clearTimeout(timer);
      message.error ? reject(new Error(message.error.message)) : resolve(message.result);
    });
    ws.send(JSON.stringify({id:1, method, params}));
  });
  ws.close();
  return result;
};
try {
  const tabs = await (await fetch(`${base}/json/list`)).json();
  if (input.action === 'list') {
    console.log(JSON.stringify({ok:true, value:tabs.filter(t => t.type === 'page').map(t => ({id:t.id,url:t.url,title:t.title}))}));
  } else {
    const tab = tabs.find(t => t.id === input.tab);
    if (!tab) throw new Error(`CDP tab missing: ${input.tab}`);
    let value;
    if (input.action === 'eval') {
      const result = await send(tab.webSocketDebuggerUrl, 'Runtime.evaluate', {expression:input.code, returnByValue:true, awaitPromise:true});
      if (result.exceptionDetails) throw new Error(result.exceptionDetails.exception?.description || result.exceptionDetails.text);
      value = result.result.value;
    } else if (input.action === 'navigate') {
      value = await send(tab.webSocketDebuggerUrl, 'Page.navigate', {url:input.url});
      if (value.errorText) throw new Error(value.errorText);
    } else if (input.action === 'screenshot') {
      value = (await send(tab.webSocketDebuggerUrl, 'Page.captureScreenshot', {format:'png'})).data;
    } else if (input.action === 'close') {
      value = await (await fetch(`${base}/json/close/${encodeURIComponent(input.tab)}`)).text();
    } else throw new Error(`Unknown action: ${input.action}`);
    console.log(JSON.stringify({ok:true,value}));
  }
} catch (error) {
  console.log(JSON.stringify({ok:false,error:String(error.message || error)}));
  process.exitCode = 1;
}
