/* V3 MatchLab Q&A: deterministic, grounded in verified snapshot fields only. */
(() => {
  'use strict';
  const percent=new Intl.NumberFormat('tr-TR',{style:'percent',maximumFractionDigits:1});
  const decimal=new Intl.NumberFormat('tr-TR',{maximumFractionDigits:2});
  const dateTime=new Intl.DateTimeFormat('tr-TR',{timeZone:'Europe/Istanbul',dateStyle:'short',timeStyle:'medium'});
  const number=x=>{
    if(typeof x!=='number'&&typeof x!=='string'||String(x).trim()==='')return null;
    const n=Number(x);return Number.isFinite(n)?n:null;
  };
  const prob=x=>{const n=number(x);return n!==null&&n>=0&&n<=1?n:null;};
  const p=x=>percent.format(x);
  const pair=x=>Array.isArray(x)&&x.length===2&&x.every(v=>typeof v==='number'&&v>=0&&Number.isFinite(v));
  const normal=x=>String(x??'').toLocaleLowerCase('tr').replaceAll('ı','i').normalize('NFD').replace(/\p{M}/gu,'').trim();
  const starts=/\b(kadro\w*|ilk\s*(11|on bir)|sakat\w*|eksik\w*|dizilis\w*)\b/;
  function answer(question,context,now=Date.now()){
    const q=normal(question);
    const live=context?.mode==='live',manual=context?.mode==='manual',inGame=live||manual;
    const f=context?.fixture,t=Date.parse(live?context?.observation?.observed_at:context?.timestamp);
    const minute=context?.minute;
    if(live&&(!Number.isFinite(t)||now-t>360000||now-t< -30000))return {
      text:'Canlı veri güncel değil. Eski skora göre tahmin vermiyorum.',source:'Canlı veri yenilenmeli.'
    };
    const stamp=Number.isFinite(t)?' · '+dateTime.format(new Date(t))+' TSİ':'';
    const source=manual?'Elle girilen senaryo · Gerçek canlı maç kaydı değil.':
      live?'PitchAPI gözlemi + V3 canlı model'+stamp:'V3 maç önü veri paketi'+stamp;
    const say=text=>({text,source});
    if(!f)return say('Önce bir maç seç.');
    if(!q)return say('Bir soru yaz veya hazır sorulardan birini seç.');
    const prediction=inGame?context.prediction:null;
    const o=context?.observation??{};
    const base=inGame?'Mevcut skor '+o.home_goals+'–'+o.away_goals+'; '+(minute===45&&['HT','HALF_TIME'].includes(String(o.period).toUpperCase())?'devre arası':minute+'. dakika')+'. ': '';
    const why=inGame?'Canlı V3, skoru ve kalan süreyi maç önü gol beklentisiyle birleştirir.':'Maç önü V3 tahmini. Bu bir bahis oranı ya da garanti değil.';
    const change=/\b(degisti|du[şs]tu|yukseldi|artti|azaldi|neden)\b/.test(q)&&inGame;
    const priorNote=change?' Önceki tahmin burada kayıtlı olmadığı için değişimin yönünü veya miktarını söyleyemem.':'';
    if(/\b(kesin|garanti|banko|kupon|bahis oran\w*|yatir\w*)\b/.test(q))
      return say('Bu ekranda model olasılıkları var; garanti, kupon veya bahis şirketi fiyatı vermiyorum. Maç sonucu, gol veya skor ihtimalini sorabilirsin.');
    if(/\b(kirmizi kart\w*|ihrac\w*)\b/.test(q)){
      const rc=o.context?.red_cards;
      return say(inGame&&pair(rc)?base+'Doğrulanan kırmızı kartlar (ev–deplasman): '+rc.join('–')+'. Şu an canlı tahmine dahil değil.':
        'Bu maç için doğrulanmış kırmızı kart verisi görünmüyor.');
    }
    if(starts.test(q))return say('Bu ekranda zaman damgalı, doğrulanmış ilk 11 veya eksik listesi yok. Tahmini kadroyu kesin kadro diye göstermiyorum.');
    if(/\b(xg|beklenen gol|tempo\w*|baski\w*|sut\w*|kim daha iyi)\b/.test(q)){
      const xg=o.context?.xg,h=number(f.expected_home_goals),a=number(f.expected_away_goals);
      if(inGame) return say(pair(xg)?base+'Şu ana kadarki canlı xG (ev–deplasman): '+xg.map(v=>decimal.format(v)).join(' – ')+'. Bu değer şut kalitesine dair bilgi verir; mevcut olasılık hesabına katılmıyor.':
        base+'Doğrulanmış canlı xG veya şut verisi yok. Skor ve dakikadan hangi takımın baskı kurduğunu çıkaramam.');
      return say(h!==null&&a!==null?'Maç önü gol beklentisi: '+f.home_team+' '+decimal.format(h)+', '+f.away_team+' '+decimal.format(a)+'. Bu bir model beklentisi; maçta şutlardan ölçülen xG değil.':
        'Bu maç için doğrulanmış maç önü gol beklentisi yok.');
    }
    if(/\b(ilk yari|ikinci yari|iy|korner\w*|faul\w*|sari kart\w*|takim gol\w*|ev sahibi gol|deplasman gol)\b/.test(q))
      return say('Bu sürüm o pazarı cevaplamıyor. Maçın tamamı için gol, 1X2 veya KG Var sorabilirsin; diğer tabloları maç detayından kontrol et.');
    const markets=(i)=>prob(inGame?prediction?.over?.[i]:f['prob_over_'+i+'_5']);
    if(/\b(ilk gol|sonraki gol|bir gol daha|kalan surede gol|golsuz|0[-–:]0)\b/.test(q)){
      const over=prob(inGame?prediction?.nextGoal:markets(0));
      if(over===null)return say('Bu maç için gol olasılığı verisi yok.');
      const text=inGame?
        base+'Kalan sürede en az bir gol: '+p(over)+'. Bu skorda bitme: '+p(1-over)+'.':
        'Maçta en az bir gol: '+p(over)+'. 0–0 bitme: '+p(1-over)+'.';
      return say(text+' '+why+priorNote);
    }
    const line=q.match(/(?:^|\D)([0-5])[.,]5(?=$|\D)/);
    if(line){
      const over=markets(Number(line[1])),tag=line[1]+',5',alt=/\balt\b/.test(q),ust=/\bust\b/.test(q);
      if(over===null)return say('Bu maç için '+tag+' gol çizgisinde tahmin yok.');
      const details=alt&&!ust?tag+' Alt: '+p(1-over):ust&&!alt?tag+' Üst: '+p(over):tag+' Alt: '+p(1-over)+' · Üst: '+p(over);
      return say(base+details+'. '+why+priorNote);
    }
    const bracket=q.match(/\b(2|4)\s*(?:[-–/]|ile|ve| )\s*(3|5)\s*gol/);
    if(bracket&&Number(bracket[2])===Number(bracket[1])+1){
      const min=Number(bracket[1]),lo=markets(min-1),hi=markets(min+1);
      if(lo===null||hi===null||lo<hi)return say('Bu maç için geçerli gol aralığı tahmini yok.');
      return say(base+min+'–'+(min+1)+' toplam gol: '+p(lo-hi)+'. '+why+priorNote);
    }
    if(/\b(karsilikli gol|kg|btts|iki takim.*gol)\b/.test(q)){
      const both=prob(inGame?prediction?.btts:f.prob_btts_yes);
      if(both===null)return say('Bu maç için karşılıklı gol tahmini yok.');
      return say(base+'KG Var: '+p(both)+' · KG Yok: '+p(1-both)+'. '+why+priorNote);
    }
    if(/\b(mac sonucu|kim kazan\w*|favori\w*|beraberlik\w*|1x2|ms[12x]?)\b/.test(q)){
      const chances=(inGame?[prediction?.home,prediction?.draw,prediction?.away]:[f.prob_home_win,f.prob_draw,f.prob_away_win]).map(prob);
      if(chances.includes(null))return say('Bu maç için 1X2 tahmini yok.');
      return say(base+f.home_team+' '+p(chances[0])+' · Beraberlik '+p(chances[1])+' · '+f.away_team+' '+p(chances[2])+'. '+why+priorNote);
    }
    if(/\b(skor\w*|kac kac|kac biter)\b/.test(q)){
      const scores=inGame?prediction?.scores:f.top_scores;
      const shown=(Array.isArray(scores)?scores:[]).slice(0,3).map(r=>[r.score,prob(inGame?r.p:r.probability)]).filter(([k,v])=>typeof k==='string'&&v!==null);
      if(!shown.length)return say('Bu maç için doğrulanmış skor dağılımı yok.');
      return say(base+'En olası '+shown.length+' skor: '+shown.map(([k,v])=>k.replace('-','–')+' '+p(v)).join(' · ')+'. '+why+priorNote);
    }
    if(/\b(gol\s*(olur|cikar|gelir)|gol ihtimal\w*)\b/.test(q)){
      const value=prob(inGame?prediction?.nextGoal:markets(0));
      return say(value===null?'Bu maç için gol olasılığı verisi yok.':base+(inGame?'Kalan sürede':'Maçta')+' en az bir gol: '+p(value)+'. '+why+priorNote);
    }
    return say('Bu ilk sürüm seçili maçta 1X2, gol, KG Var, skor, xG ve veri durumu sorularını yanıtlıyor. Hazır sorulardan birini de seçebilirsin.');
  }

  const mounted=new WeakMap();
  function mount(host, getContext, key){
    const existing=mounted.get(host);
    if(existing?.key===key){existing.get=getContext;existing.refresh();return;}
    host.textContent='';
    const doc=host.ownerDocument,form=doc.createElement('form'),input=doc.createElement('input'),submit=doc.createElement('button');
    const intro=doc.createElement('p'),shortcuts=doc.createElement('div'),out=doc.createElement('div'),source=doc.createElement('p');
    intro.className='muted';intro.textContent='Seçili maçın verileriyle yanıt veren ilk sürüm.';
    form.className='ask-form';input.type='search';input.maxLength=180;input.required=true;
    input.setAttribute('aria-label','Seçili maç hakkında soru');input.placeholder='Örn. 3,5 üst ihtimali ne?';
    submit.type='submit';submit.className='live-button';submit.textContent='Sor';form.append(input,submit);
    shortcuts.className='ask-shortcuts';out.className='ask-answer';out.setAttribute('role','status');source.className='muted';
    const state={key,get:getContext,last:'',refresh(){
      if(!state.last)return;
      const r=answer(state.last,state.get());
      if(out.textContent!==r.text)out.textContent=r.text;
      if(source.textContent!==r.source)source.textContent=r.source;
    }};
    const live=getContext().mode!=='prematch';
    const examples=live?['İlk gol çıkar mı?','3,5 Üst?','Canlı xG var mı?','Kim kazanır?']:
      ['Kim kazanır?','3,5 Üst?','2–3 gol?','En olası skorlar?'];
    for(const q of examples){
      const b=doc.createElement('button');b.type='button';b.className='live-button';b.textContent=q;
      b.onclick=()=>{input.value=q;state.last=q;state.refresh();};shortcuts.append(b);
    }
    form.onsubmit=e=>{e.preventDefault();state.last=input.value.trim();state.refresh();};
    host.append(intro,shortcuts,form,out,source);
    mounted.set(host,state);
  }
  globalThis.MatchLabAsk={answer,mount};
})();
