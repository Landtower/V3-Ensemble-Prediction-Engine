/* In-play conditional goals model. No account credentials in this bundle. */
(() => {
  'use strict';
  const source='https://raw.githubusercontent.com/Landtower/V3-Ensemble-Prediction-Engine/live-feed/live.json';
  const integer=(x,min,max)=>Number.isInteger(x)&&x>=min&&x<=max;
  const rate=(x)=>x!==''&&x!=null&&Number.isFinite(Number(x))&&Number(x)>0&&Number(x)<=15;
  function halftimeFactors(f, minute, options){
    const c=options?.calibration;
    const phase=String(options?.period??'').toUpperCase();
    if (minute!==45 || !['HT','HALF_TIME'].includes(phase) || c?.version!==1 || c?.phase!=='halftime'
        || !Array.isArray(c.competition_ids) || !c.competition_ids.includes(f.competition_id)
        || !/^\d{4}-\d{2}-\d{2}$/.test(c.last_training_date)
        || !(f.kickoff_date_local>c.last_training_date) || !Array.isArray(c.factors)
        || c.factors.length!==2 || !c.factors.every(x=>typeof x==='number'&&x>=.55&&x<=1.55))return null;
    return c.factors;
  }
  function calculate(f, h, a, minute, options){
    if(!integer(h,0,30)||!integer(a,0,30)||!integer(minute,0,89)
        ||!rate(f.expected_home_goals)||!rate(f.expected_away_goals))return null;
    const left=(90-minute)/90;
    const pmf=lambda=>{
      const p=[Math.exp(-lambda)];
      for(let i=1;i<=40;i++)p.push(p[i-1]*lambda/i);
      return p;
    };
    const fitted=halftimeFactors(f,minute,options);
    const hp=pmf(Number(f.expected_home_goals)*left*(fitted?.[0]??1));
    const ap=pmf(Number(f.expected_away_goals)*left*(fitted?.[1]??1));
    const final=[],over=[0,0,0,0,0,0];let home=0,draw=0,away=0,btts=0,total=0;
    for(let i=0;i<hp.length;i++)for(let j=0;j<ap.length;j++){
      const x=h+i,y=a+j,p=hp[i]*ap[j]; total+=p;
      final.push({score:`${x}–${y}`,p});
      if(x>y)home+=p;else if(x===y)draw+=p;else away+=p;
      if(x&&y)btts+=p;
      over.forEach((_,k)=>{if(x+y>k+.5)over[k]+=p});
    }
    const norm=x=>Math.max(0,Math.min(1,x/total));
    return {calibrated:Boolean(fitted),scores:final.sort((x,y)=>y.p-x.p).slice(0,3).map(x=>({...x,p:norm(x.p)})),
      home:norm(home),draw:norm(draw),away:norm(away),btts:norm(btts),over:over.map(norm),nextGoal:norm(total-hp[0]*ap[0])};
  }
  const aliases=new Map([
    ['aek','aek athens'],['aek athens fc','aek athens'],['galatasaray sk','galatasaray'],
    ['bayer leverkusen','leverkusen'],['bayer 04 leverkusen','leverkusen'],['besiktas jk','besiktas'],
    ['man united','manchester united'],['man city','manchester city'],['psg','paris saint germain'],['paris','paris saint germain'],
    ['fc kairat','kairat almaty'],['universitatea craiova','u craiova']
  ]);
  function canon(s){
    const key=String(s??'').toLowerCase().replace(/ı/g,'i').normalize('NFD')
      .replace(/\p{M}/gu,'').replace(/[^a-z0-9]+/g,' ').trim();
    return aliases.get(key)||key;
  }
  function findFixture(row, fixtures, requirePrediction=true){
    const dt=new Date(row.kickoff_utc);
    if(!Number.isFinite(dt.getTime()))return null;
    const dates=new Set([dt.toISOString().slice(0,10), new Date(dt.getTime()+3*3600000).toISOString().slice(0,10)]);
    const matches=fixtures.filter(f=>f.competition_id===row.competition_id&&dates.has(f.kickoff_date_local)
      &&canon(f.home_team)===canon(row.home_team)&&canon(f.away_team)===canon(row.away_team));
    return matches.length===1&&(!requirePrediction||matches[0].has_prediction)?matches[0]:null;
  }
  const age=(t,now=Date.now())=>(now-Date.parse(t))/1000;
  function activeRows(feed,now=Date.now()){
    if(feed?.version!==1||!Array.isArray(feed.matches)||!(-30<=age(feed.generated_at,now)&&age(feed.generated_at,now)<=1080))return null;
    return feed.matches.filter(r=>r && -30<=age(r.observed_at,now)&&age(r.observed_at,now)<=360);
  }
  const cardLabels={ready:'Tahmin hazır',delayed:'Veri gecikiyor',unmatched:'Maç eşleşmedi',
    no_model:'Maç önü gol tahmini yok',phase:'Bu maç anında tahmin yok',loading:'Maç verisi yükleniyor',
    unverified:'Skor/dakika doğrulanmadı',source_error:'Skor kaynağı yanıt vermedi',queue:'Sırada, henüz kontrol edilmedi'};
  function cards(feed,fixtures,now=Date.now()){
    const fresh=activeRows(feed,now);
    const verified=new Set((fresh??[]).map(r=>r.id));
    const known=new Map();
    const mark=(r,reason,checkedAt)=>{if(r?.id&&r.home_team&&r.away_team)known.set(r.id,{r,reason,checkedAt})};
    for(const r of Array.isArray(feed?.matches)?feed.matches:[]){
      if(!r?.id)continue;
      let reason='delayed';
      if(verified.has(r.id)){
        const f=fixtures?findFixture(r,fixtures,false):null;
        const period=String(r.period??'').toUpperCase(),ht=['HT','HALF_TIME'].includes(period);
        const eligible=['1H','2H','HT','FIRST_HALF','SECOND_HALF','HALF_TIME'].includes(period)&&
          integer(ht?45:r.minute,0,89);
        reason=!fixtures?'loading':!f?'unmatched':!eligible?'phase':
          !f.has_prediction||!rate(f.expected_home_goals)||!rate(f.expected_away_goals)?'no_model':'ready';
      }
      mark(r,reason,r.observed_at);
    }
    for(const r of Array.isArray(feed?.unavailable_matches)?feed.unavailable_matches:[]){
      if(!known.has(r?.id))mark(r,fresh&&Object.hasOwn(cardLabels,r.reason)&&r.reason!=='ready'?r.reason:
        fresh?'unverified':'delayed',feed.generated_at);
    }
    return [...known.values()];
  }
  function captureObservation(memory,observed,fixture,calibration){
    if(!fixture?.match_id||!observed?.id||!Number.isFinite(Date.parse(observed.kickoff_utc)))return null;
    const key=fixture.match_id+':'+observed.id+':'+observed.kickoff_utc;
    const ts=Date.parse(observed.observed_at),last=memory.get(key);
    const period=String(observed.period??'').toUpperCase();
    if(!Number.isFinite(ts)||!['1H','2H','HT','FIRST_HALF','SECOND_HALF','HALF_TIME'].includes(period))return null;
    if(last&&ts<=last.timestamp)return ts===last.timestamp?last:null;
    const minute=['HT','HALF_TIME'].includes(period)?45:observed.minute;
    const prediction=calculate(fixture,observed.home_goals,observed.away_goals,minute,{period,calibration});
    if(!prediction)return null;
    const current={timestamp:ts,observation:observed,prediction,
      previous:last?{observation:last.observation,prediction:last.prediction}:null};
    memory.delete(key);memory.set(key,current);
    if(memory.size>80)memory.delete(memory.keys().next().value);
    return current;
  }
  function makeUI({el,esc,pct,section,table,totals,clubs,data,filterLeague,onError}){
    let timer=null, expiry=null, generation=0, lastFeed=null, selected=null, activated=false, busy=false;
    const observations=new Map();
    const panel=el('livePanel'), list=el('liveList'), stat=el('liveFeedStatus'), preview=el('livePrediction');
    function render(f,s,manual=false){
      const old=preview.querySelector('.ask-card');
      const taskKey=(manual?'manual:':'live:')+String(s.id??f?.match_id??s.home_team);
      const title=`${s.home_team} – ${s.away_team}`;
      const period=String(s.period??'').toUpperCase();
      const validPeriod=manual||['1H','2H','HT','FIRST_HALF','SECOND_HALF','HALF_TIME'].includes(period);
      const saved=!manual&&f&&validPeriod?captureObservation(observations,s,f,data()?.live_calibration):null;
      const p=saved?.prediction??(f&&validPeriod?calculate(f,s.home_goals,s.away_goals,period==="HT"||period==="HALF_TIME"?45:s.minute,
        {period,calibration:data()?.live_calibration}):null);
      const note=manual?'Elle girilen senaryo; canlı yayın verisi değil.':`PitchAPI · Gözlem: ${new Date(s.observed_at).toLocaleTimeString('tr-TR',{timeZone:'Europe/Istanbul'})} TSİ`;
      const context=s.context??{};
      const labels=[['xg','Canlı xG'],['red_cards','Kırmızı kart']].filter(([key])=>
        Array.isArray(context[key])&&context[key].length===2&&context[key].every(v=>typeof v==='number'&&Number.isFinite(v)));
      const contextText=labels.map(([key,label])=>`${label}: ${context[key].map(v=>v.toLocaleString('tr-TR',{maximumFractionDigits:2})).join('–')}`).join(' · ');
      const makeTotals=p?totals('Maç sonu toplam gol (mevcut gol dahil)',p.over.map((v,i)=>[String(i+.5).replace('.',','),1-v,v])):'';
      let unavailable='Bu maç V3 fikstüründe güvenle eşleşmedi veya maç önü gol modeli yok.';
      if(f)unavailable='Bu maç durumu için 90 dakika tahmini gösterilmiyor (uzatma veya geçersiz dakika/skor).';
      preview.innerHTML=`<h3>${esc(title)}</h3><p><strong>${esc(s.home_goals)}–${esc(s.away_goals)}</strong> · ${esc(s.clock || (period==='HT'?'Devre arası':s.minute+"′"))}</p><p class="muted">${esc(note)}</p>`
        +(contextText?`<p class="muted">${esc(contextText)} · Bilgi amaçlı; tahmine dahil değil.</p>`:'')
        +(p&&s.home_goals===0&&s.away_goals===0?`<p>İlk gol çıkar: <strong>${pct(p.over[0])}</strong> · Maç 0–0 biter: <strong>${pct(1-p.over[0])}</strong></p>`:'')
        +(p?`<div class="scores">${p.scores.map(x=>`<div class="score"><b>${esc(x.score)}</b>${pct(x.p)}</div>`).join('')}</div>`
        +section('Maç sonucu ve gol',table('90 dakika sonucuna göre',[
          ['Ev sahibi',p.home],['Beraberlik',p.draw],['Deplasman',p.away],
          ['Karşılıklı gol var',p.btts],['Karşılıklı gol yok',1-p.btts]
        ])+makeTotals,true)
        +`<p class="muted">${p.calibrated?'Devre arası tahmini: lig verisiyle düzeltilmiş kalan gol beklentisi.':'Temel canlı tahmin: skor, dakika ve maç önü gol beklentisi.'} Kırmızı kart ve xG etkisi dahil değil; uzatma tahmini yapılmaz.</p>`
        :`<p class="muted">${esc(unavailable)}</p>`);
      if(p&&globalThis.MatchLabAsk){
        const reuse=old?.dataset.context===taskKey,card=reuse?old:preview.ownerDocument.createElement('details');
        if(!reuse){
          card.className='market ask-card';card.dataset.context=taskKey;
          const summary=preview.ownerDocument.createElement('summary');
          summary.textContent='V3 AI · Maça Sor';card.append(summary,preview.ownerDocument.createElement('div'));
        }
        preview.append(card);
        MatchLabAsk.mount(card.lastElementChild,()=>({
          mode:manual?'manual':'live',fixture:f,prediction:p,observation:s,previous:saved?.previous,
          minute:['HT','HALF_TIME'].includes(period)?45:s.minute
        }),taskKey);
      }
    }
    const timeOf=t=>Number.isFinite(Date.parse(t))?new Date(t).toLocaleTimeString('tr-TR',{timeZone:'Europe/Istanbul',hour:'2-digit',minute:'2-digit',second:'2-digit'})+' TSİ':'—';
    function drawFeed(){
      clearTimeout(expiry);
      if(!activated)return;
      const now=Date.now(), fresh=activeRows(lastFeed,now), fixtureData=data()?.fixtures;
      const rows=cards(lastFeed,fixtureData,now);
      const calibration=data()?.live_calibration;
      for(const {r,reason} of rows){
        if(reason==='ready')captureObservation(observations,r,findFixture(r,fixtureData??[]),calibration);
      }
      const filtered=rows.filter(({r})=>!filterLeague()||r.competition_id===filterLeague());
      if(lastFeed){
        const caption=fresh==null?'Veri güncel değil. Eski skorla tahmin gösterilmiyor.':
          rows.length&&!filtered.length?'Seçili ligde güncel canlı maç kaydı yok.':
          lastFeed.active_count?`${lastFeed.active_count} canlı maç · ${fresh.length} güncel skor`:'Son kontrolde kapsanan canlı maç yok.';
        stat.textContent=caption+' Son kontrol: '+timeOf(lastFeed.generated_at);
      }
      list.innerHTML=filtered.map(({r,reason,checkedAt})=>{
        const hasScore=verifiedScore(fresh,r.id);
        const content=`${esc(r.home_team)} – ${esc(r.away_team)}${hasScore?` <b>${esc(r.home_goals)}–${esc(r.away_goals)}</b>`:''}<small>${hasScore?esc(r.clock)+' · ':''}${esc(clubs().get(r.competition_id)||r.competition_id)}</small><small><strong>${esc(cardLabels[reason])}</strong> · ${reason==='delayed'?'Son kayıt':'Güncelleme'}: ${esc(timeOf(checkedAt))}</small>`;
        return hasScore?`<button class="fixture" type="button" data-live-id="${esc(r.id)}" aria-pressed="${r.id===selected}">${content}</button>`:
          `<div class="fixture live-static">${content}</div>`;
      }).join('');
      list.querySelectorAll('button').forEach(btn=>btn.onclick=()=>{
        selected=btn.dataset.liveId;
        drawFeed();
      });
      if(selected){
        const entry=filtered.find(({r})=>r.id===selected);
        if(entry&&verifiedScore(fresh,selected)) render(findFixture(entry.r,fixtureData??[]),entry.r);
        else{selected=null;preview.textContent='Maçın güncel canlı verisi yok. Tahmin gösterilmiyor.';}
      }
      const expiryTimes=[Date.parse(lastFeed?.generated_at)+1080020,...(fresh??[]).map(r=>Date.parse(r.observed_at)+360020)];
      const next=Math.min(...expiryTimes.filter(t=>t>now));
      if(Number.isFinite(next))expiry=setTimeout(drawFeed,next-now);
    }
    const verifiedScore=(fresh,id)=>fresh?.some(r=>r.id===id)??false;
    async function refresh(){
      if(!activated||busy)return;
      busy=true;
      const g=generation;
      if(lastFeed)drawFeed();
      try{
        const response=await fetch(source,{cache:'no-store',signal:AbortSignal.timeout(9000)});
        if(!response.ok)throw Error('live feed');
        const feed=await response.json();
        if(!activated||g!==generation)return;
        if(feed?.version!==1||!Array.isArray(feed.matches))throw Error('live format');
        lastFeed=feed;
        drawFeed();
      }catch{
        if(!activated||g!==generation)return;
        if(!lastFeed||activeRows(lastFeed)===null)drawFeed();
        if(!lastFeed)stat.textContent='Canlı kaynak şu anda alınamıyor. Elle senaryo girebilirsin.';
        else stat.textContent+=' · Yeni kontrol yanıt vermedi.';
      }finally{busy=false;}
    }
    function fillManual(){
      const fixtures=(data()?.fixtures??[]).filter(f=>f.has_prediction&&f.is_upcoming&&(!filterLeague()||f.competition_id===filterLeague()));
      const sel=el('liveManualMatch'),keep=sel.value;
      sel.innerHTML='<option value="">Maç seç</option>'+fixtures.map(f=>`<option value="${esc(f.match_id)}">${esc(f.kickoff_date_local)} · ${esc(f.home_team)} – ${esc(f.away_team)}</option>`).join('');
      if(fixtures.some(f=>f.match_id===keep))sel.value=keep;
    }
    el('liveRefresh').onclick=refresh;
    el('liveManual').onsubmit=event=>{
      event.preventDefault();
      const f=data()?.fixtures?.find(x=>x.match_id===el('liveManualMatch').value);
      if(!f){preview.textContent='Önce maç seç.';return;}
      selected=null;drawFeed();
      render(f,{home_team:f.home_team,away_team:f.away_team,home_goals:Number(el('liveHomeGoals').value),
        away_goals:Number(el('liveAwayGoals').value),minute:Number(el('liveMinute').value),
        period:el('liveHalftime').checked?'HT':''},true);
    };
    return {
      enter(){ if(activated){fillManual();drawFeed();refresh();return;}
        activated=true;generation++;panel.hidden=false;fillManual();drawFeed();refresh();timer=setInterval(refresh,30000);},
      leave(){if(activated){activated=false;generation++;clearInterval(timer);clearTimeout(expiry);}
        panel.hidden=true;selected=null;preview.textContent='Canlı bir maç seç veya skoru elle gir.';},
      onFilter(){if(activated){fillManual();drawFeed();refresh();}},
    };
  }
  globalThis.MatchLabLive={calculate,findFixture,activeRows,cards,captureObservation,makeUI};
})();
