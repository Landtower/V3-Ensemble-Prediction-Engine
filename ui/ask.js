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
  function followUp(question,previous){
    const q=normal(question), earlier=normal(previous);
    if(/^(?:(?:peki|ya)\s+)?(?:alt|ust)(?:\s+(?:olasiligi|ihtimali|yuzdesi|ne|nedir|mi|mu)){0,3}[?!.\s]*$/.test(q)){
      const line=earlier.match(/(?:^|\D)([0-5])[.,]5(?=$|\D)/);
      if(line)return line[1]+',5 '+(/\balt\b/.test(q)?'Alt':'Üst')+' ihtimali?';
    }
    if(/^(?:(?:peki|ya)\s+)?(?:yok|kg yok)(?:\s+(?:ihtimali|ne|nedir|mu|mi)){0,3}[?!.\s]*$/.test(q)&&
      /\b(kg|btts|karsilikli gol)\b/.test(earlier))return 'KG Yok ihtimali?';
    return String(question??'').trim();
  }
  const oldStamp=record=>dateTime.format(new Date(record.observation.observed_at))+' TSİ';
  const asScore=record=>record.home_goals+'–'+record.away_goals;
  function comparison(context,t){
    const a=context.previous,o=context.observation;
    if(context.mode!=='live'||!a?.observation||!a.prediction||!context.prediction||!o?.id||
      a.observation.id!==o.id||a.observation.kickoff_utc!==o.kickoff_utc||
      !(Date.parse(a.observation.observed_at)<t))return null;
    return a;
  }
  function movement(label,before,after){
    const a=prob(before),b=prob(after);
    if(a===null||b===null)return '';
    const from=p(a),to=p(b);
    return label+': '+(from===to?to+' (aynı)':from+' → '+to);
  }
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
    const change=/\b(degist\w*|dustu|yukseldi|artti|azaldi|neden|once\w*|fark\w*)\b/.test(q)&&inGame;
    const prior=comparison(context,t);
    const priorNote=(title,before,after)=>{
      if(!change)return '';
      if(!prior)return ' Önceki doğrulanmış tahmin bu oturumda yok.';
      const line=movement(title,before,after);
      return line?' Önceki kayıt '+oldStamp(prior)+' ('+asScore(prior.observation)+'): '+line+'.':' Önceki kayıtta bu pazar ölçülemiyor.';
    };
    if(/^(?:peki\s+)?(?:ne degisti|neler degisti|onceki tahmin|once kac(ti)?|iki kaydi karsilastir)[?!.\s]*$/.test(q)){
      if(!prior)return say(inGame?'Karşılaştırma için aynı maça ait iki farklı doğrulanmış canlı kayıt gerekiyor. Elle girilen senaryolar bu geçmişe katılmaz.':'Bu karşılaştırma sadece canlı maç kayıtlarında yapılır.');
      const metrics=[
        movement('Kalan sürede gol',prior.prediction.nextGoal,prediction.nextGoal),
        movement('3,5 Üst',prior.prediction.over?.[3],prediction.over?.[3]),
        movement('KG Var',prior.prediction.btts,prediction.btts)
      ].filter(Boolean);
      const phase=record=>['HT','HALF_TIME'].includes(String(record.period).toUpperCase())?'devre arası':record.minute+'. dakika';
      return say('Önceki kayıt '+oldStamp(prior)+': '+phase(prior.observation)+', '+asScore(prior.observation)+
        ' → Şimdi: '+phase(o)+', '+asScore(o)+'. '+metrics.join(' · ')+'. Yüzdeler V3’ün iki kayıttaki tahminleri.');
    }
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
      return say(text+' '+why+priorNote('Kalan sürede gol',prior?.prediction.nextGoal,over));
    }
    const line=q.match(/(?:^|\D)([0-5])[.,]5(?=$|\D)/);
    if(line){
      const over=markets(Number(line[1])),tag=line[1]+',5',alt=/\balt\b/.test(q),ust=/\bust\b/.test(q);
      if(over===null)return say('Bu maç için '+tag+' gol çizgisinde tahmin yok.');
      const details=alt&&!ust?tag+' Alt: '+p(1-over):ust&&!alt?tag+' Üst: '+p(over):tag+' Alt: '+p(1-over)+' · Üst: '+p(over);
      return say(base+details+'. '+why+priorNote(tag+(alt&&!ust?' Alt':' Üst'),alt&&!ust?(prob(prior?.prediction.over?.[Number(line[1])])===null?null:1-prior.prediction.over[Number(line[1])]):prior?.prediction.over?.[Number(line[1])],alt&&!ust?1-over:over));
    }
    const bracket=q.match(/\b(2|4)\s*(?:[-–/]|ile|ve| )\s*(3|5)\s*gol/);
    if(bracket&&Number(bracket[2])===Number(bracket[1])+1){
      const min=Number(bracket[1]),lo=markets(min-1),hi=markets(min+1);
      if(lo===null||hi===null||lo<hi)return say('Bu maç için geçerli gol aralığı tahmini yok.');
      const before=[prob(prior?.prediction.over?.[min-1]),prob(prior?.prediction.over?.[min+1])];
      const history=before.includes(null)||before[0]<before[1]?null:before[0]-before[1];
      return say(base+min+'–'+(min+1)+' toplam gol: '+p(lo-hi)+'. '+why+priorNote(min+'–'+(min+1)+' toplam gol',history,lo-hi));
    }
    if(/\b(karsilikli gol|kg|btts|iki takim.*gol)\b/.test(q)){
      const both=prob(inGame?prediction?.btts:f.prob_btts_yes);
      if(both===null)return say('Bu maç için karşılıklı gol tahmini yok.');
      const no=/\byok\b/.test(q),before=prob(prior?.prediction.btts);
      const row=no?'KG Yok: '+p(1-both)+' · KG Var: '+p(both):'KG Var: '+p(both)+' · KG Yok: '+p(1-both);
      return say(base+row+'. '+why+priorNote(no?'KG Yok':'KG Var',no&&before!==null?1-before:before,no?1-both:both));
    }
    if(/\b(mac sonucu|kim kazan\w*|favori\w*|beraberlik\w*|1x2|ms[12x]?)\b/.test(q)){
      const chances=(inGame?[prediction?.home,prediction?.draw,prediction?.away]:[f.prob_home_win,f.prob_draw,f.prob_away_win]).map(prob);
      if(chances.includes(null))return say('Bu maç için 1X2 tahmini yok.');
      return say(base+f.home_team+' '+p(chances[0])+' · Beraberlik '+p(chances[1])+' · '+f.away_team+' '+p(chances[2])+'. '+why+priorNote('Ev sahibi galibiyeti',prior?.prediction.home,chances[0]));
    }
    if(/\b(skor\w*|kac kac|kac biter)\b/.test(q)){
      const scores=inGame?prediction?.scores:f.top_scores;
      const shown=(Array.isArray(scores)?scores:[]).slice(0,3).map(r=>[r.score,prob(inGame?r.p:r.probability)]).filter(([k,v])=>typeof k==='string'&&v!==null);
      if(!shown.length)return say('Bu maç için doğrulanmış skor dağılımı yok.');
      return say(base+'En olası '+shown.length+' skor: '+shown.map(([k,v])=>k.replace('-','–')+' '+p(v)).join(' · ')+'. '+why);
    }
    if(/\b(gol\s*(olur|cikar|gelir)|gol ihtimal\w*)\b/.test(q)){
      const value=prob(inGame?prediction?.nextGoal:markets(0));
      return say(value===null?'Bu maç için gol olasılığı verisi yok.':base+(inGame?'Kalan sürede':'Maçta')+' en az bir gol: '+p(value)+'. '+why+priorNote('Kalan sürede gol',prior?.prediction.nextGoal,value));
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
    const examples=live?['Ne değişti?','İlk gol çıkar mı?','3,5 Üst?','Canlı xG var mı?','Kim kazanır?']:
      ['Kim kazanır?','3,5 Üst?','2–3 gol?','En olası skorlar?'];
    function ask(question){
      const q=followUp(question,state.last);
      if(q){state.last=q;state.refresh();}
    }
    for(const q of examples){
      const b=doc.createElement('button');b.type='button';b.className='live-button';b.textContent=q;
      b.onclick=()=>{input.value=q;ask(q);};shortcuts.append(b);
    }
    form.onsubmit=e=>{e.preventDefault();ask(input.value);};
    host.append(intro,shortcuts,form,out,source);
    mounted.set(host,state);
  }
  globalThis.MatchLabAsk={answer,followUp,mount};
})();
