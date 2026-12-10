// Independent text notes, one state and one autosave queue per PDF page.
export function createPageNotes({id,viewport,csrf,toggle,download}){
  const pages=new Map();
  const defaults={fontSize:24,font:'sans-serif',bold:false,italic:false,color:'#183049'};
  const normalizeStyle=value=>{
    const v=value||{};
    return {fontSize:Number.isInteger(v.fontSize)&&v.fontSize>=12&&v.fontSize<=72?v.fontSize:defaults.fontSize,font:['sans-serif','serif','monospace'].includes(v.font)?v.font:defaults.font,bold:v.bold===true,italic:v.italic===true,color:['#183049','#222222','#b91c1c','#1d4ed8','#17654e','#7c3aed'].includes(v.color)?v.color:defaults.color};
  };
  const dirty=s=>s.area.value!==s.saved||JSON.stringify(s.style)!==JSON.stringify(s.savedStyle);
  function applyStyle(s){
    const f=s.style;
    Object.assign(s.area.style,{fontSize:f.fontSize+'px',fontFamily:f.font,fontWeight:f.bold?'700':'400',fontStyle:f.italic?'italic':'normal',color:f.color});
    s.size.value=String(f.fontSize);s.font.value=f.font;s.color.value=f.color;
    s.bold.setAttribute('aria-pressed',String(f.bold));s.italic.setAttribute('aria-pressed',String(f.italic));
    s.smaller.disabled=!s.loaded||f.fontSize<=12;s.larger.disabled=!s.loaded||f.fontSize>=72;
  }
  function editStyle(s,patch){
    if(!s.loaded)return;
    s.style=normalizeStyle({...s.style,...patch});applyStyle(s);
    if(!s.conflict){status(s,'Alterações pendentes…');schedule(s)}
  }
  let visible=true, expanded=false;
  try{visible=localStorage.getItem('study-pdf-side-notes')!=='0'}catch{}
  const syncVisibility=()=>{
    viewport.classList.toggle('page-notes-hidden',!visible);
    viewport.classList.toggle('page-notes-expanded',expanded);
    toggle.setAttribute('aria-pressed',String(visible));
    toggle.textContent=visible?'Ocultar folhas':'Mostrar folhas';
  };
  syncVisibility();
  const status=(s,msg,error=false)=>{s.status.textContent=msg;s.status.dataset.error=String(error)};
  const url=s=>'/pdfs/'+id+'/notes/'+s.n;
  async function readResponse(response){
    const data=await response.json().catch(()=>({}));
    if(!response.ok&&response.status!==409)throw Error(data.error||'HTTP '+response.status);
    if(typeof data.text!=='string'||!Number.isInteger(data.version))throw Error('Resposta inválida do servidor');
    return {data,conflict:response.status===409};
  }
  async function load(s){
    if(s.loaded||s.loading)return;
    s.loading=true;s.retry.hidden=true;
    status(s,'Carregando…');
    try{
      const {data}=await readResponse(await fetch(url(s),{cache:'no-store'}));
      s.area.value=data.text;s.saved=data.text;s.version=data.version;s.loaded=true;s.area.disabled=false;
      s.clear.disabled=false;s.format.disabled=false;s.style=normalizeStyle(data.style);s.savedStyle={...s.style};applyStyle(s);
      status(s,data.text?'Salvo':'Folha em branco');
    }catch(e){status(s,'Não foi possível carregar: '+e.message,true);s.retry.hidden=false}
    finally{s.loading=false}
  }
  function schedule(s){
    clearTimeout(s.timer);
    if(s.conflict)return;
    s.timer=setTimeout(()=>save(s),800);
  }
  async function save(s){
    if(s.saving)return s.saving;
    if(!s.loaded||s.conflict)return false;
    if(!dirty(s)){status(s,s.saved?'Salvo':'Folha em branco');return true}
    clearTimeout(s.timer);
    const value=s.area.value,formatting={...s.style};
    s.retry.hidden=true;status(s,'Salvando…');
    s.saving=(async()=>{
      try{
        const {data,conflict}=await readResponse(await fetch(url(s),{method:'POST',headers:{'Content-Type':'application/json','X-CSRFToken':csrf},body:JSON.stringify({text:value,version:s.version,style:formatting})}));
        if(conflict){
          s.conflict=data;s.resolve.hidden=false;status(s,'Outra aba alterou esta folha. Seu texto não foi descartado.',true);return false;
        }
        s.saved=data.text;s.version=data.version;s.savedStyle=normalizeStyle(data.style);
        status(s,!dirty(s)?'Salvo':'Alterações pendentes…');
        return true;
      }catch(e){status(s,'Falha ao salvar: '+e.message+'. Seu texto continua aqui.',true);s.retry.hidden=false;return false}
    })();
    const ok=await s.saving;s.saving=null;
    if(ok&&dirty(s))schedule(s);
    return ok;
  }
  const observer=new IntersectionObserver(entries=>{
    for(const e of entries){
      if(e.isIntersecting){const s=pages.get(Number(e.target.dataset.notePage));if(s&&visible)load(s)}
    }
  },{rootMargin:'400px 0px'});
  function button(label,cls=''){
    const b=document.createElement('button');b.type='button';b.textContent=label;b.className=cls;return b;
  }
  function create(n,paper){
    const row=document.createElement('div');row.className='pdf-study-row';
    const panel=document.createElement('aside');panel.className='pdf-page-notes';panel.dataset.notePage=n;panel.setAttribute('aria-label','Anotações da página '+n);
    const head=document.createElement('div');head.className='page-note-head';
    const title=document.createElement('strong');title.textContent='Anotações · página '+n;
    const expand=button('Expandir','note-action'),clear=button('Limpar','note-action');clear.disabled=true;
    const state=document.createElement('span');state.className='page-note-status';state.setAttribute('role','status');state.textContent='Carregando ao visualizar';
    const area=document.createElement('textarea');area.className='page-note-area';area.placeholder='Escreva seu resumo, macetes, dúvidas e observações desta página…';area.setAttribute('aria-label','Anotações da página '+n);area.maxLength=20000;area.disabled=true;area.spellcheck=true;
    const retry=button('Tentar novamente','note-action');retry.hidden=true;
    const resolve=document.createElement('div');resolve.className='page-note-conflict';resolve.hidden=true;
    const mine=button('Salvar meu texto','note-action'),server=button('Usar versão salva','note-action');
    resolve.append(mine,server);
    const format=document.createElement('fieldset');format.className='page-note-format';format.disabled=true;format.setAttribute('aria-label','Formatação de toda a folha');
    const smaller=button('A−','note-action'),larger=button('A+','note-action'),bold=button('B','note-action note-bold'),italic=button('I','note-action note-italic'),reset=button('Padrão','note-action');
    for(const [el,label] of [[smaller,'Diminuir letra'],[larger,'Aumentar letra'],[bold,'Negrito em toda a folha'],[italic,'Itálico em toda a folha'],[reset,'Restaurar formatação padrão']]){el.title=label;el.setAttribute('aria-label',label)}
    const size=document.createElement('input');size.type='number';size.min='12';size.max='72';size.step='1';size.setAttribute('aria-label','Tamanho da letra');
    const font=document.createElement('select');font.setAttribute('aria-label','Fonte da folha');for(const [v,label] of [['sans-serif','Arial / sem serifa'],['serif','Serifada'],['monospace','Monoespaçada']])font.add(new Option(label,v));
    const color=document.createElement('select');color.setAttribute('aria-label','Cor do texto');for(const [v,label] of [['#183049','Azul escuro'],['#222222','Preto'],['#b91c1c','Vermelho'],['#1d4ed8','Azul'],['#17654e','Verde'],['#7c3aed','Roxo']])color.add(new Option(label,v));
    format.append(smaller,size,larger,font,bold,italic,color,reset);
    head.append(title,expand,clear);panel.append(head,format,state,area,retry,resolve);
    row.append(paper,panel);viewport.append(row);
    const s={n,panel,area,status:state,clear,retry,resolve,format,smaller,larger,bold,italic,size,font,color,style:{...defaults},savedStyle:{...defaults},saved:'',version:0,loaded:false,loading:false,saving:null,conflict:null};
    applyStyle(s);
    smaller.onclick=()=>editStyle(s,{fontSize:Math.max(12,s.style.fontSize-2)});
    larger.onclick=()=>editStyle(s,{fontSize:Math.min(72,s.style.fontSize+2)});
    size.onchange=()=>editStyle(s,{fontSize:Math.max(12,Math.min(72,Math.round(Number(size.value)||s.style.fontSize)))});
    font.onchange=()=>editStyle(s,{font:font.value});color.onchange=()=>editStyle(s,{color:color.value});
    bold.onclick=()=>editStyle(s,{bold:!s.style.bold});italic.onclick=()=>editStyle(s,{italic:!s.style.italic});
    reset.onclick=()=>editStyle(s,defaults);
    pages.set(n,s);
    area.addEventListener('input',()=>{if(!s.conflict){status(s,'Alterações pendentes…');schedule(s)}});
    area.addEventListener('blur',()=>{if(s.loaded&&!s.conflict&&dirty(s))save(s)});
    area.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='s'){e.preventDefault();save(s)}});
    retry.onclick=()=>s.loaded?save(s):load(s);
    clear.onclick=()=>{if(confirm('Limpar somente as anotações da página '+n+'?')){area.value='';schedule(s);status(s,'Alterações pendentes…')}};
    expand.onclick=()=>{expanded=!expanded;syncVisibility();for(const p of pages.values())p.panel.querySelector('.page-note-head .note-action').textContent=expanded?'Reduzir':'Expandir'};
    mine.onclick=()=>{if(s.conflict&&confirm('Substituir a versão salva pelo texto desta folha?')){s.version=s.conflict.version;s.saved=s.conflict.text;s.savedStyle=normalizeStyle(s.conflict.style);s.conflict=null;resolve.hidden=true;save(s)}};
    server.onclick=()=>{if(s.conflict&&confirm('Descartar o texto local e utilizar a versão salva no banco?')){s.version=s.conflict.version;s.saved=s.conflict.text;s.savedStyle=normalizeStyle(s.conflict.style);s.style={...s.savedStyle};area.value=s.saved;applyStyle(s);s.conflict=null;resolve.hidden=true;status(s,'Salvo')}};
    observer.observe(panel);
    return row;
  }
  toggle.onclick=()=>{
    visible=!visible;syncVisibility();
    try{localStorage.setItem('study-pdf-side-notes',visible?'1':'0')}catch{}
    if(visible)for(const s of pages.values()){observer.unobserve(s.panel);observer.observe(s.panel)}
  };
  function pending(){return [...pages.values()].some(s=>s.loaded&&(s.conflict||s.saving||dirty(s)))}
  async function flush(){
    for(const s of pages.values()){
      if(s.saving)await s.saving;
      if(s.conflict)return false;
      if(s.loaded&&dirty(s)&&!await save(s))return false;
    }
    return !pending();
  }
  download.onclick=async e=>{
    e.preventDefault();if(await flush())location.href=download.href;
    else alert('Há folhas com alterações pendentes ou conflito. Resolva antes de exportar.');
  };
  function reservedWidth(){
    if(!visible||matchMedia('(max-width:760px)').matches)return 0;
    const first=pages.values().next().value;
    return first?first.panel.getBoundingClientRect().width+16:0;
  }
  return {create,flush,pending,reservedWidth};
}
