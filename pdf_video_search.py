"""Optional YouTube Data API search; no video downloading or scraping."""
import os
import json
import re
import html
import time
import threading
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

ID=re.compile(r"^[A-Za-z0-9_-]{11}$")
_lock=threading.Lock()
_cache={}
_calls=[]
def configured():
    return bool(os.getenv("YOUTUBE_API_KEY","").strip())

def search(query):
    key=os.getenv("YOUTUBE_API_KEY","").strip()
    if not key:raise ValueError("Busca automática não configurada. Use a busca no YouTube ou cole o link de uma aula.")
    now=time.monotonic()
    with _lock:
        for k,(when,_) in list(_cache.items()):
            if now-when>3600:_cache.pop(k,None)
        if query in _cache:return _cache[query][1]
        _calls[:]=[t for t in _calls if now-t<86400]
        if len(_calls)>=60 or (_calls and now-_calls[-1]<3):
            raise ValueError("Limite temporário de buscas atingido. Use a busca externa ou tente novamente.")
        _calls.append(now)
    params=dict(part="snippet",type="video",videoEmbeddable="true",videoSyndicated="true",maxResults=5,relevanceLanguage="pt",regionCode="BR",safeSearch="moderate",q=query)
    req=Request("https://youtube.googleapis.com/youtube/v3/search?"+urlencode(params),headers={"X-Goog-Api-Key":key,"Accept":"application/json"})
    try:
        with urlopen(req,timeout=8) as response:
            data=json.loads(response.read(512000))
    except HTTPError as exc:
        raise ValueError("YouTube recusou a busca (HTTP "+str(exc.code)+"). Use a busca externa.") from None
    except (OSError,ValueError):
        raise ValueError("Não foi possível consultar o YouTube. Use a busca externa.") from None
    results=[]
    for item in data.get("items",[]):
        vid=item.get("id",{}).get("videoId","")
        snip=item.get("snippet",{})
        if isinstance(vid,str) and ID.fullmatch(vid):
            results.append(dict(id=vid,title=html.unescape(str(snip.get("title",""))[:300]),channel=html.unescape(str(snip.get("channelTitle",""))[:200])))
    with _lock:
        if len(_cache)>=128:_cache.pop(next(iter(_cache)))
        _cache[query]=(time.monotonic(),results)
    return results
