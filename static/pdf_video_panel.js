// Video lessons are loaded only after an explicit click; PDF notes remain independent.
const videoIdPattern=/^[A-Za-z0-9_-]{11}$/;
export function youtubeId(value){
  const raw=value.trim();
  if(videoIdPattern.test(raw))return raw;
  try{
    const u=new URL(raw);
    if(u.protocol!=='https:'&&u.protocol!=='http:')return '';
    if(u.username||u.password)return '';
    const host=u.hostname.toLowerCase();
    const parts=u.pathname.split('/').filter(Boolean);
    let id='';
    if(host==='youtu.be'&&parts.length===1)id=parts[0];
    else if(['youtube.com','www.youtube.com','m.youtube.com','www.youtube-nocookie.com','youtube-nocookie.com'].includes(host)){
      if(u.pathname==='/watch')id=u.searchParams.get('v')||'';
      else if(['embed','shorts','live'].includes(parts[0])&&parts.length===2)id=parts[1];
    }
    return videoIdPattern.test(id)?id:'';
  }catch{return ''}
}
export function pageTopic(items,context){
  const lines=[];let line='';
  for(const item of items||[]){
    if(typeof item.str!=='string')continue;
    line+=(line?' ':'')+item.str;
    if(item.hasEOL){lines.push(line.trim());line=''}
  }
  if(line.trim())lines.push(line.trim());
  const clean=s=>s.replace(/\s+/g,' ').trim();
  const marker=lines.findIndex(s=>/\bETAPA\s+\d+/i.test(s));
  const candidates=lines.slice(marker>=0?marker:0,marker>=0?marker+4:4).map(clean).filter(s=>s.length>=5&&!/^(SEEDF\s*\/|BASE:|PÁGINA\s+\d+)/i.test(s));
  const heading=candidates.filter(s=>s.length<=130).join(' ').slice(0,155);
  return clean([context,heading,'aula explicada concursos'].filter(Boolean).join(' ')).slice(0,300);
}
const dcnLessons=[
  {id:'C3AE9hbSYUU',title:'DCN do Ensino Fundamental de 9 Anos (Resolução CNE/CEB 7/2010) — Guia completo para concursos',channel:'Aula geral da resolução'},
  {id:'wiV2KXJ72JA',title:'Resolução CNE/CEB nº 7/2010 — Diretrizes Curriculares Nacionais para o Ensino Fundamental',channel:'Trajetória Concursos'}
];
export function createVideoPanel({id,context,enabled,getPage,getPdf}){
  const $=x=>document.getElementById(x);
  const panel=$('pdf-video-panel'),toggle=$('toggle-pdf-video'),query=$('video-query'),player=$('video-player'),results=$('video-results'),message=$('video-message'),link=$('video-external-search'),watch=$('video-watch-external'),search=$('video-search'),paste=$('video-url');
  let serial=0,selected='',openPage=0,searching=false;
  const say=t=>{message.textContent=t};
  function updateLink(){link.href='https://www.youtube.com/results?search_query='+encodeURIComponent(query.value.trim()||context||'videoaulas concursos')}
  function stop(){player.replaceChildren();watch.hidden=true}
  function play(vid,title){
    if(!videoIdPattern.test(vid))return;
    selected=vid;
    stop();
    const frame=document.createElement('iframe');
    frame.title=title||'Videoaula do YouTube';
    frame.src='https://www.youtube-nocookie.com/embed/'+vid+'?autoplay=1&playsinline=1&rel=0';
    frame.allow='accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share';
    frame.allowFullscreen=true;frame.referrerPolicy='strict-origin-when-cross-origin';
    player.append(frame);watch.href='https://www.youtube.com/watch?v='+vid;watch.hidden=false;
    say('Se a reprodução incorporada estiver bloqueada, use Abrir vídeo no YouTube.');
  }
  function showVideos(videos){
    results.replaceChildren();
    for(const v of videos){
      if(!videoIdPattern.test(v.id))continue;
      const b=document.createElement('button');b.type='button';b.className='video-result';
      const t=document.createElement('strong');t.textContent=v.title;
      const sub=document.createElement('small');sub.textContent=v.channel||'YouTube';
      b.append(t,sub);b.onclick=()=>play(v.id,v.title);results.append(b);
    }
  }
  async function usePage(){
    const ticket=++serial;
    searching=false;search.disabled=!enabled;stop();results.replaceChildren();selected='';
    openPage=getPage();$('video-page-label').textContent='Página '+openPage;
    query.value=(context+' aula explicada concursos').trim().slice(0,300);updateLink();
    say('Identificando o assunto da página…');
    try{
      const pdf=getPdf();
      if(pdf){
        const page=await pdf.getPage(openPage),text=await page.getTextContent();
        if(ticket!==serial||panel.hidden)return;
        query.value=pageTopic(text.items,context);
      }
    }catch{}
    if(ticket!==serial||panel.hidden)return;
    updateLink();
    if(/(?:7\s*[/\-]\s*2010|7\s+de\s+dezembro\s+de\s+2010|diretrizes curriculares nacionais.*ensino fundamental)/i.test(query.value+' '+context)){
      showVideos(dcnLessons);
      say('Aulas gerais da resolução selecionadas. Para uma explicação mais específica, refine o assunto e busque.');
    }else say(enabled?'Confira o assunto e clique em Buscar videoaulas.':'Confira o assunto, abra a pesquisa no YouTube e cole o link da aula que quiser assistir.');
  }
  function setOpen(open){
    panel.hidden=!open;toggle.setAttribute('aria-expanded',String(open));toggle.textContent=open?'Minimizar vídeo':'▶ Videoaula';
    if(open){usePage();$('video-minimize').focus()}
    else{serial++;stop();searching=false;search.disabled=!enabled;toggle.focus()}
  }
  toggle.onclick=()=>setOpen(panel.hidden);
  $('video-minimize').onclick=()=>setOpen(false);
  $('video-current-page').onclick=usePage;
  query.oninput=updateLink;
  search.disabled=!enabled;
  search.onclick=async()=>{
    if(!enabled||searching)return;
    const q=query.value.trim();
    if(q.length<3){say('Informe o assunto da aula.');return}
    const ticket=++serial;searching=true;search.disabled=true;say('Buscando no YouTube…');
    try{
      const response=await fetch('/pdfs/'+id+'/video-search',{method:'POST',headers:{'Content-Type':'application/json','X-CSRFToken':document.querySelector('meta[name=csrf-token]').content},body:JSON.stringify({query:q,consent:true})});
      const data=await response.json().catch(()=>({}));
      if(ticket!==serial||panel.hidden)return;
      if(!response.ok)throw Error(data.error||'Falha na consulta.');
      showVideos(Array.isArray(data.videos)?data.videos:[]);
      say(results.children.length?'Escolha uma aula para assistir aqui.':'Nenhuma aula encontrada. Ajuste o assunto ou pesquise no YouTube.');
    }catch(e){if(ticket===serial&&!panel.hidden)say(e.message)}
    finally{if(ticket===serial){searching=false;search.disabled=!enabled}}
  };
  $('video-play-url').onclick=()=>{const vid=youtubeId(paste.value);if(!vid){say('Cole um link válido de vídeo do YouTube.');return}play(vid,'Videoaula escolhida')};
  paste.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();$('video-play-url').click()}});
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!panel.hidden&&panel.contains(document.activeElement)){e.preventDefault();setOpen(false)}});
  return {pageChanged(n){if(!panel.hidden)$('video-current-page').textContent=n===openPage?'Atualizar assunto':'Usar página '+n}};
}
