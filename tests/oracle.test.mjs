import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {readFileSync} from 'node:fs';
const source=readFileSync(new URL('../public/online.js',import.meta.url),'utf8');
function fixture(){
 const state={};
 const Lampa={Storage:{get:()=>false,set:(k,v)=>state[k]=v},Activity:{push:x=>state.activity=x},Select:{show:x=>state.menu=x},Input:{edit:(_,cb)=>cb('  Manual  ')}};
 const window={Lampa,lampac_plugin:true,__XOT_MOD_LOADED:true};
 vm.runInNewContext(source.replace('function showHelp','window.choose=chooseQuery;function showHelp'),{window,Lampa,document:{getElementsByTagName:()=>[]},location:{origin:'https://example.org'},setTimeout(){},console:{info(){}}});
 return {state,choose:window.choose};
}
const show={name:'Темрява',original_name:'Dark',first_air_date:'2017-12-01',external_ids:{imdb_id:'tt5753856'},alternative_titles:{results:[{title:'DARK'},{title:'Тьма'}]}};
test('TV series keeps name and external ID without editing original',()=>{
 const {state,choose}=fixture();choose(show,{id:'lampac'});state.menu.onSelect(state.menu.items[0]);
 assert.equal(state.activity.movie.imdb_id,'tt5753856');assert.equal(state.activity.movie.title,'Темрява');assert.equal(state.activity.search_two,'Dark');assert.equal(state.activity.component,'lampac');assert.equal(show.title,undefined);
});
test('distinct names and retry using original title',()=>{
 const {state,choose}=fixture();choose(show,{id:'filmix'});assert.equal(state.menu.items.length,5);
 state.menu.onSelect(state.menu.items[2]);assert.equal(state.activity.clarification,true);assert.equal(state.activity.search,'Dark');assert.equal(state.online_mod_balanser,'filmix');
});
test('movie aliases and translations',()=>{
 const {state,choose}=fixture();choose({title:'A',alternative_titles:{titles:[{title:'B'}]},translations:{translations:[{data:{title:'C'}}]}},{id:'lampac'});
 assert.equal(state.menu.items[2].query,'B');assert.equal(state.menu.items[3].query,'C');
});
test('manual search through TV keyboard',()=>{
 const {state,choose}=fixture();choose(show,{id:'rezka2'});state.menu.onSelect(state.menu.items.at(-1));assert.equal(state.activity.search,'Manual');
});
test('ID-only source skips text prompt',()=>{
 const {state,choose}=fixture();choose(show,{id:'cdnvideohub'});assert.equal(state.menu,undefined);assert.equal(state.activity.clarification,false);assert.equal(state.online_mod_balanser,'cdnvideohub');
});