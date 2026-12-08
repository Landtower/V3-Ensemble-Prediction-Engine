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
  function marketFor(question,defaults=''){
    const q=normal(question);
    if(/\b(ilk yari|ikinci yari|iy|korner\w*|faul\w*|kart\w*|takim gol\w*|ev sahibi golu|deplasman golu)\b/.test(q))return null;
    const line=q.match(/(?:^|\D)([0-5])[.,]5(?=$|\D)/);
    if(line){
      const k=Number(line[1]),under=/\balt\b/.test(q);
      return {key:'total'+k+(under?'under':'over'),label:k+',5 '+(under?'Alt':'Üst'),
        value:(f,pred)=>{const v=prob(pred?pred.over?.[k]:f['prob_over_'+k+'_5']);return v===null?null:under?1-v:v;},
        actual:(h,a)=>under?h+a<=k:h+a>k};
    }
    const r=q.match(/\b(2|4)\s*(?:[-–/]|ile|ve|\s)\s*(3|5)\s*gol/);
    if(r&&+r[2]===+r[1]+1){
      const low=+r[1],high=+r[2];
      return {key:'range'+low,label:low+'–'+high+' gol',value:(f,pred)=>{
        const i=low-1,j=high;
        const x=prob(pred?pred.over?.[i]:f['prob_over_'+i+'_5']),y=prob(pred?pred.over?.[j]:f['prob_over_'+j+'_5']);
        return x===null||y===null||x<y?null:x-y;
      },actual:(h,a)=>h+a>=low&&h+a<=high};
    }
    if(/\b(karsilikli gol|kg|btts)\b/.test(q)){
      const no=/\byok\b/.test(q);
      return {key:no?'bttsNo':'btts',label:no?'KG Yok':'KG Var',value:(f,pred)=>{
        const v=prob(pred?pred.btts:f.prob_btts_yes);return v===null?null:no?1-v:v;
      },actual:(h,a)=>no?!(h>0&&a>0):h>0&&a>0};
    }
    if(/\b(ilk gol|bir gol daha|sonraki gol|kalan surede gol|gol olur)\b/.test(q)){
      return {key:'next',label:'Kalan sürede gol',value:(f,pred)=>prob(pred?pred.nextGoal:f.prob_over_0_5),actual:(h,a)=>h+a>0};
    }
    return defaults?marketFor(defaults):null;
  }
  function sample(fixtures,f,market,value){
    let n=0,hits=0;
    const band=v=>Math.min(9,Math.floor(v*10+1e-10)),bucket=band(value);
    if(!f?.kickoff_date_local||!f.competition_id||prob(value)===null)return {n,hits,band:bucket};
    for(const old of fixtures??[]){
      if(old.competition_id!==f.competition_id||old.is_upcoming!==false||!old.has_prediction||
        !old.kickoff_date_local||old.kickoff_date_local>=f.kickoff_date_local)continue;
      const h=number(old.actual_home_goals),a=number(old.actual_away_goals),v=market.value(old);
      if(!Number.isInteger(h)||h<0||!Number.isInteger(a)||a<0||v===null||band(v)!==bucket)continue;
      n++;hits+=Number(market.actual(h,a));
    }
    return {n,hits,band:bucket};
  }
  function explain(question,context){
    const f=context.fixture,o=context.observation??{},pred=context.prediction;
    if(context.mode!=='prematch'){
      const h=number(f.expected_home_goals),a=number(f.expected_away_goals);
      const contextBits=[];
      if(pair(o.context?.xg))contextBits.push('canlı xG');
      if(pair(o.context?.red_cards))contextBits.push('kırmızı kart');
      return 'Hesaba girenler: skor '+o.home_goals+'–'+o.away_goals+', '+context.minute+'. dakika ve maç önü gol beklentisi'+
        (h!==null&&a!==null?' (ev–deplasman: '+decimal.format(h)+' / '+decimal.format(a)+')':'')+'. '+
        (pred?.calibrated?'Bu devre arası hesabında lig geçmişiyle düzeltilmiş kalan gol beklentisi kullanıldı. ':'')+
        (contextBits.length?'Verisi görünen ama hesaba girmeyen: '+contextBits.join(', ')+'. ':
          'Bu kayıtta doğrulanmış canlı xG veya kırmızı kart verisi yok; eksik veri sıfır sayılmadı. ')+
        'Maç önü lig geçmişi, aynı canlı skor ve dakikadaki doğruluk yerine kullanılmaz.';
    }
    if(/\b(skor\w*)\b/.test(normal(question)))
      return 'Olası skorlar V3’ün gol simülasyonundan gelir. Bu hesap, maç sonucu için kullanılan kalibre edilmiş 1X2 modelinden ayrıdır.';
    if(/\b(kim kazan\w*|mac sonucu|favori\w*|1x2)\b/.test(normal(question)))
      return 'Ev sahibi, beraberlik ve deplasman yüzdeleri V3’ün kalibre edilmiş 1X2 modelinden gelir. Yayımlanan veri, bu maçta hangi bileşenin tek başına ne kadar etki yaptığını göstermiyor.';
    const market=marketFor(question);
    if(!market)return 'Maç sonucunda kalibre edilmiş V3 1X2 kullanılır. Gol ve skor yüzdeleri ayrı gol simülasyonundan gelir. Belirli bir pazarın geçmişini görmek için örneğin «3,5 Üst neye dayanıyor?» diye sor.';
    const value=market.value(f);
    if(value===null)return market.label+' için bu maçta doğrulanmış model yüzdesi yok.';
    const h=sample(context.fixtures,f,market,value);
    const label=market.key==='next'?'Maçta gol':market.label;
    return label+': '+p(value)+'. Bu, V3 gol simülasyonunun çıktısı. '+
      (h.n?'Aynı ligde ve aynı '+(h.band*10)+'–'+((h.band+1)*10)+'% bandında '+h.hits+'/'+h.n+
        ' geçmiş maçta gerçekleşti'+(h.n<30?' (örnek az).':'.'):'Aynı lig ve tahmin bandında karşılaştırılabilir geçmiş maç yok.')+
      ' Bu geçmiş oran tek maç için güven puanı değildir.';
  }
  function scenario(question,context){
    const q=normal(question), o=context.observation??{}, current=context.prediction, minute=context.minute;
    if(context.mode==='prematch'||!current||!Number.isInteger(minute))
      return 'Bu senaryo için Canlı sekmesinde güncel bir maçı seç veya skoru ve dakikayı elle gir.';
    const home=/\b(ev sahibi|ev takim\w*)\b/.test(q),away=/\b(deplasman|konuk)\b/.test(q);
    if(home===away||!/\bgol\b/.test(q)||/\b(?:[2-9]|iki|uc|dort|bes)\s+gol\s+(?:atarsa|bulursa)\b/.test(q))
      return 'Bir takım için tek gol varsayımı destekleniyor. Örnek: «Ev sahibi 65. dakikada gol atarsa 3,5 Üst?»';
    const found=q.match(/\b(?:dk\.?\s*)?(\d{1,3})\s*(?:[’']\s*(?:te|ta|de|da)?|(?:te|ta|de|da)\b|\.\s*dakika\w*|\s*dakika\w*|\s*dk\b)/);
    const halftime=['HT','HALF_TIME'].includes(String(o.period).toUpperCase()),first=halftime?46:minute;
    const target=found?Number(found[1]):first;
    if(!Number.isInteger(target)||target<first||target>89)
      return 'Varsayım dakikası '+first+' ile 89 arasında olmalı. Geçmiş dakikaya veya uzatmaya olay eklemiyorum.';
    const market=marketFor(q,/\b(ust|alt|gol araligi)\b/.test(q)?'':'3,5 üst');
    if(!market)return 'Senaryoda bakmak istediğin pazarı seç: «3,5 Üst», «2–3 gol» veya «KG Var» gibi.';
    const h=o.home_goals+(home?1:0),a=o.away_goals+(away?1:0);
    if(!Number.isInteger(h)||!Number.isInteger(a))return 'Önce geçerli bir canlı skor gerekli.';
    const after=globalThis.MatchLabLive?.calculate(context.fixture,h,a,target);
    const x=market.value(context.fixture,current),y=after?market.value(context.fixture,after):null;
    if(x===null||y===null)return 'Bu senaryo için model olasılığını hesaplayamadım.';
    return 'Şu an '+minute+'′ '+o.home_goals+'–'+o.away_goals+': '+market.label+' '+p(x)+'. '+
      'Varsayım: '+(home?'Ev sahibi':'Deplasman')+' '+target+'′ tek gol atarsa skor '+h+'–'+a+', '+market.label+' '+p(y)+'. '+
      (target>minute?'O ana kadar başka gol olmadığını varsayıyorum. ':'')+
      'Bu, golün gerçekleşme ihtimali değil, gol olursa çıkan senaryo. Kayda girmez.';
  }
  function rankMatches(question,fixtures,history){
    const market=marketFor(question);
    if(!market)return {error:'Bir pazar seç: «2–3 gol ihtimaline göre sırala», «3,5 Üst» veya «KG Var» gibi.'};
    const rows=(fixtures??[]).slice(0,3).map(f=>{
      const value=market.value(f),summary=value===null?null:sample(history,f,market,value);
      return {fixture:f,value,summary};
    }).sort((a,b)=>(b.value??-1)-(a.value??-1));
    if(rows.length<2)return {error:'Önce karşılaştırmak için iki veya üç maç seç.'};
    const known=rows.filter(r=>r.value!==null).length;
    return {label:market.key==='next'?'Maçta gol':market.label,rows,known};
  }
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
    if(/\b(gol atarsa|gol bulursa|gol gelirse|gol olursa|varsay\w*|senaryo\w*)\b/.test(q))
      return say(scenario(question,context));
    if(/\b(neye dayan\w*|hangi veri\w*|nasil hesaplan\w*|veri eksik\w*|benzer tahmin\w*)\b/.test(q))
      return say(explain(question,context));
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
    const examples=live?['Ne değişti?','Ev sahibi gol atarsa 3,5 Üst?','Tahmin neye dayanıyor?','İlk gol çıkar mı?','3,5 Üst?','Canlı xG var mı?','Kim kazanır?']:
      ['Kim kazanır?','3,5 Üst neye dayanıyor?','2–3 gol?','En olası skorlar?'];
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
  globalThis.MatchLabAsk={answer,followUp,rankMatches,sample,mount};
})();
