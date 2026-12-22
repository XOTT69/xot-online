const vm=require('node:vm'),assert=require('node:assert/strict'),fs=require('node:fs');
const source=fs.readFileSync(__dirname+'/index.html','utf8').split('<script>')[1].split('</script>')[0];
const map={},mem={},body=element('body');
function element(type){
 const x={tagName:type.toUpperCase(),children:[],appendChild(c){this.children.push(c);c.parentNode=this},focus(){document.activeElement=this},contains(e){return this.children.includes(e)},querySelector(q){if(q==='.active')return this.children.find(x=>x.className==='active');return this.children.find(x=>x.tagName==='BUTTON')||this.children[0].querySelector(q)},querySelectorAll(t){return this.children.filter(c=>c.tagName===t.toUpperCase())},replaceChild(a,b){this.children[this.children.indexOf(b)]=a;a.parentNode=this},removeAttribute(){},pause(){},load(){},play(){return Promise.resolve()}};
 Object.defineProperty(x,'innerHTML',{set(){this.children=[]}});
 return x
}
for(let tag of ['main','header','video','#msg'])body.appendChild(map[tag]=element(tag));
const document={querySelector:k=>map[k],createElement:element,addEventListener(type,fn,capture){if(type==="keydown"&&capture)this.press=fn}};
const ctx={document,window:{scrollTo(){},addEventListener(){}},localStorage:{getItem:k=>mem[k],setItem:(k,v)=>mem[k]=v},fetch:async path=>({ok:true,json:async()=>({'/meta':{rating:'9.2'},'/check':{ok:true},'/catalog':[{title:'Dark',id:'tt123',type:'series'}],'/sources':[{key:'one',label:'Source'}],'/open':[{src:'https://example.org/video.mp4',label:'720p'}]})[path]}),setInterval(){},setTimeout(){},clearTimeout(){}};
const tick=()=>new Promise(r=>setImmediate(r));
(async()=>{
 vm.runInNewContext(source,ctx);await tick();
 assert.equal(ctx.tab,-1);assert.equal(ctx.main.children[0].className,'spot');const keys=k=>document.press({keyCode:k,preventDefault(){}});
 keys(40);assert.equal(document.activeElement.textContent,'Фільми');
 keys(38);assert.equal(document.activeElement.textContent,'Головна');
 keys(39);assert.equal(document.activeElement.textContent,'▶  Відкрити');
 ctx.home(0);await tick();assert.equal(ctx.rows.children.length,1);
 ctx.rows.children[0].onclick();assert.equal(ctx.current.title,'Dark');
 ctx.main.children.find(b=>b.textContent.includes('До обраного')).onclick();
 assert.equal(JSON.parse(mem.xot_fav).length,1);
 ctx.main.children.find(b=>b.textContent==='Знайти джерела').onclick();await tick();
 document.activeElement.onclick();await tick();document.activeElement.onclick();
 assert.equal(ctx.video.src,'https://example.org/video.mp4');ctx.video.currentTime=90;
 for(const keyCode of [39,37]){
   let prevented=false,stopped=false;
   document.press({keyCode,preventDefault(){prevented=true},stopPropagation(){stopped=true}});
   assert.ok(prevented&&stopped);assert.equal(ctx.video.currentTime,keyCode===39?105:90)
 }
 ctx.back();
 assert.equal(JSON.parse(mem.xot_hist)[0].at,90);assert.equal(ctx.video.hidden,true);
 ctx.back();ctx.back();ctx.back();assert.equal(ctx.stack.length,0);
 assert.equal(JSON.parse(mem.xot_recent)[0].title,'Dark');
 ctx.home(5);await tick();assert.equal(ctx.tab,5);
 ctx.home(0);await tick();ctx.detail(ctx.rows.children.length?{title:'Dark',id:'tt123',type:'series'}:{});document.activeElement.onclick();await tick();
 assert.equal(ctx.video.hidden,false);console.log('TV flow OK');
 ctx.stop();
 assert.equal(ctx.audio('MVO [1080, Ukr, UATeam]'),'UA');
 assert.equal(ctx.audio('Дубляж [Rus, Amedia]'),'RU');
 assert.equal(ctx.audio('Дубляж [4K, +UA]'),'UA');
 assert.equal(ctx.audio('480p'),'');
 assert.equal(ctx.audio('Ukr / Rus'),'UA + RU');
 let movie={type:'movie',id:'tt0133093',title:'The Matrix'},node={};
 ctx.fetch=async()=>({ok:true,json:async()=>({tt0133093:'Матриця'})});
 ctx.heading(movie,node);ctx.requestNames();await tick();
 assert.equal(node.textContent,'Матриця');assert.equal(movie.title,'The Matrix');
 ctx.current={type:'series',title:'Series',id:'tt12345'};
 const first={label:'S1 E3 · 3 серия · 1080p',src:'https://example.org/a.mp4'};
 const other={label:'S1 E4 · 4 серия',src:'https://example.org/b.mp4'};
 const russian={label:'S1 E3 · Rus',src:'https://example.org/c.mp4'};
 const good={label:'S1 E3 · 720p',src:'https://example.org/d.mp4'};
 ctx.providers=[{key:'backup',label:'Other · UA'}];
 ctx.fetch=async()=>({ok:true,json:async()=>[other,russian,good]});
 ctx.play(first,['Filmix','MVO Ukr'],[first,other,russian]);ctx.video.onerror();await tick();
 assert.equal(ctx.video.src,good.src);assert.ok(ctx.failed(first.src));ctx.stop();
 ctx.play(first,['Filmix','MVO Ukr'],[],true);await tick();
 assert.equal(ctx.video.src,good.src);assert.equal(ctx.video.hidden,false);ctx.stop();
 ctx.providers=[];ctx.play(good,['Filmix','MVO Ukr'],[good,other,russian]);ctx.video.onerror();await tick();
 assert.equal(ctx.video.hidden,true);
 let button={isConnected:true,style:{},textContent:'Test'};
 ctx.registerStream({src:'https://example.org/bad.mp4'},[],button);
 let probe=element('video');ctx.document.createElement=()=>probe;ctx.nextTest();
 probe.error={code:4};probe.onerror();assert.ok(button.hidden);
 console.log('UA/RU, translation, episode, stream check and fallback OK');
})()
