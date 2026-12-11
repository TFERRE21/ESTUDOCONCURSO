// Prepare legal text for natural narration, without changing PDF content.
export function voiceRank(v){
  const lang=(v.lang||'').toLowerCase().replace('_','-'),name=(v.name||'').toLowerCase();
  const natural=/natural|neural|premium|enhanced|online/.test(name);
  const google=/google/.test(name);
  const female=/female|feminina|francisca|maria|luciana|helena|raquel|letícia|leticia|fernanda|vitória|vitoria|camila|joana|isabela|sofia/.test(name);
  return (lang==='pt-br'?300:lang.startsWith('pt')?30:0)+(natural?120:0)+(google?70:0)+(v.localService===false?15:0)+(female?10:0)+(v.default?1:0);
}
const ord=['','primeiro','segundo','terceiro','quarto','quinto','sexto','sétimo','oitavo','nono'];
export function prepareNarration(text,clarity=true,pageNumber=null){
  if(!clarity)return text.trim();
  const roman=s=>{const values={I:1,V:5,X:10,L:50,C:100,D:500,M:1000};let total=0;for(let i=0;i<s.length;i++)total+=(values[s[i]]<(values[s[i+1]]||0)?-1:1)*values[s[i]];return total};
  let raw=text.replace(/\r\n?/g,'\n');
  if(pageNumber!==null){const lines=raw.trimEnd().split('\n');if(lines.at(-1).trim()===String(pageNumber))lines.pop();raw=lines.join('\n')}
  return raw
    .replace(/\u00ad/g,'').replace(/\r\n?/g,'\n')
    .replace(/^[ \t]*(?:SEEDF|SEDF)\s*\/[^\n]*$/gim,'')
    .replace(/\bArts?\.\s*(\d+)(?:[º°o])?/gi,(m,n)=>'Artigo '+(Number(n)<10&&Number(n)>0?ord[Number(n)]:n))
    .replace(/§\s*(\d+)(?:[º°o])?/g,(m,n)=>'Parágrafo '+(Number(n)<10&&Number(n)>0?ord[Number(n)]:n))
    .replace(/\b(?:n[º°]|n\.)\s*/gi,'número ')
    .replace(/(^|[;\n]\s*|\.\s+)([IVXLCDM]{1,7})(?:\s*[-–—.:)]\s*|\s+(?=[a-zà-ú]))/gm,(m,p,n)=>p+'Inciso '+roman(n)+', ')
    .replace(/\b([Ii]ncisos?)\s+([IVXLCDM]{1,7})\b/g,(m,p,n)=>p+' '+roman(n))
    .replace(/\bLDB\b/g,'L D B').replace(/\bPPP\b/g,'P P P').replace(/\bCF\/88\b/g,'Constituição Federal de 1988')
    .replace(/[ \t]+/g,' ').replace(/ *\n */g,'\n')
    .split('\n').filter(Boolean).join('\n').trim();
}
export function splitNarration(text,limit=240){
  const chunks=[];
  // Preserve paragraph boundaries and split at punctuation whenever possible.
  const paragraphs=text.split(/\n+/).reduce((out,line)=>{line=line.trim();if(!line)return out;const prev=out.at(-1);if(prev&&!/[.!?;:]$/.test(prev)&&prev.length>55&&!/^(Artigo|Parágrafo|Inciso|Exemplo|Atenção|Entenda|Macete)\b/i.test(line)){out[out.length-1]=prev+' '+line}else out.push(line);return out},[]);
  for(const paragraph of paragraphs){
    let rest=paragraph.replace(/\s+/g,' ').trim();
    while(rest){
      if(rest.length<=limit){chunks.push({text:rest,pause:240});break}
      let end=-1;
      for(const m of rest.slice(0,limit+1).matchAll(/[.!?;:]\s/g))if(m.index>=Math.min(45,limit/2))end=m.index+1;
      if(end<0)end=rest.lastIndexOf(' ',limit);
      if(end<1)end=limit;
      const part=rest.slice(0,end).trim();
      chunks.push({text:part,pause:/[.!?]$/.test(part)?240:/[;:]$/.test(part)?150:45});
      rest=rest.slice(end).trim();
    }
  }
  return chunks;
}
