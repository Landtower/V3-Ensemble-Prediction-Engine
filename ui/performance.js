(() => {
  'use strict';
  const markets={result:'Maç sonucu · 1X2',over35:'3,5 Üst',btts:'KG Var',range23:'2–3 gol',range45:'4–5 gol',scores:'İlk üç skor'};
  const numeric=x=>x!==null&&x!==undefined&&String(x).trim()!==''&&Number.isFinite(Number(x))?Number(x):null;
  const probability=x=>{const n=numeric(x);return n!==null&&n>=0&&n<=1?n:null;};
  const ranges={range23:[2,3,'prob_over_1_5','prob_over_3_5'],range45:[4,5,'prob_over_3_5','prob_over_5_5']};
  const goal=x=>{const n=numeric(x);return Number.isInteger(n)&&n>=0?n:null;};
  function settled(f){
    const h=goal(f.actual_home_goals),a=goal(f.actual_away_goals);
    return f.has_prediction&&h!==null&&a!==null?[h,a]:null;
  }
  function row(f,market){
    const actual=settled(f);if(!actual)return null;
    const [h,a]=actual;
    if(market==='result'){
      const raw=[f.prob_home_win,f.prob_draw,f.prob_away_win].map(probability);
      if(raw.includes(null)||Math.abs(raw.reduce((x,y)=>x+y,0)-1)>0.001)return null;
      const index=raw.indexOf(Math.max(...raw)),y=h>a?0:h===a?1:2;
      return {p:raw[index],actual:Number(index===y),hit:Number(index===y),
        brier:raw.reduce((acc,p,i)=>acc+(p-Number(i===y))**2,0)};
    }
    if(market==='scores'){
      const scores=f.top_scores;
      if(!Array.isArray(scores)||scores.length!==3||new Set(scores.map(s=>s.score)).size!==3)return null;
      const probs=scores.map(s=>probability(s.probability));
      if(probs.includes(null))return null;
      const p=probs.reduce((acc,v)=>acc+v,0);
      if(p>1.00001)return null;
      const y=Number(scores.some(s=>s.score===h+'-'+a));
      return {p:Math.min(p,1),actual:y,hit:y,brier:(p-y)**2};
    }
    let p,actualEvent;
    if(Object.hasOwn(ranges,market)){
      const [min,max,lower,upper]=ranges[market];
      const lo=probability(f[lower]),hi=probability(f[upper]);
      if(lo===null||hi===null||lo<hi)return null;
      p=lo-hi;actualEvent=Number(h+a>=min&&h+a<=max);
    }else if(market==='over35'||market==='btts'){
      p=probability(market==='over35'?f.prob_over_3_5:f.prob_btts_yes);
      if(p===null)return null;
      actualEvent=Number(market==='over35'?h+a>=4:h>0&&a>0);
    }else return null;
    return {p,actual:actualEvent,hit:Number(Number(p>=0.5-Number.EPSILON)===actualEvent),brier:(p-actualEvent)**2};
  }
  function summarize(fixtures,market){
    const bins=Array.from({length:10},()=>({n:0,sumP:0,sumY:0}));
    let n=0,hits=0,sum=0,events=0;
    for(const f of fixtures){
      const r=row(f,market);if(!r)continue;
      ++n;hits+=r.hit;sum+=r.brier;events+=r.actual;
      const bin=bins[Math.min(9,Math.floor(r.p*10+1e-9))];bin.n++;bin.sumP+=r.p;bin.sumY+=r.actual;
    }
    return {n,hits,brier:n?sum/n:null,eventRate:n?events/n:null,bins};
  }
  // Same-day scores cannot train the baseline for other games that day.
  // Evaluate both models on the exact same matches after a 30-match warm-up.
  function historicalBaseline(fixtures,market,minPrior=30){
    if(!Object.hasOwn(ranges,market))return null;
    const days=new Map();
    for(const f of fixtures){
      const d=f.kickoff_date_local,r=row(f,market);
      if(!r||typeof d!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(d))continue;
      if(!days.has(d))days.set(d,[]);
      days.get(d).push(r);
    }
    let prior=0,events=0,n=0,baselineError=0,modelError=0;
    for(const d of [...days.keys()].sort()){
      const rows=days.get(d);
      if(prior>=minPrior){
        const p=events/prior;
        for(const r of rows){baselineError+=(p-r.actual)**2;modelError+=r.brier;n++;}
      }
      prior+=rows.length;
      events+=rows.reduce((sum,r)=>sum+r.actual,0);
    }
    return {n,baselineBrier:n?baselineError/n:null,modelBrier:n?modelError/n:null};
  }
  const checkpoints=[30,45,60,75];
  const checkpointLabel=m=>m===45?'Devre arası':m+'′';
  const simpleTeamRate=1.35;
  const pregameKeys={result:['prob_home_win','prob_draw','prob_away_win'],over35:['prob_over_3_5'],btts:['prob_btts_yes'],goal:['prob_over_0_5']};
  function liveVector(prediction,market){
    if(!prediction)return null;
    if(market==='result')return [prediction.home,prediction.draw,prediction.away];
    if(market==='btts')return [prediction.btts];
    return [prediction.over?.[market==='over35'?3:0]];
  }
  function forecastError(values,actual){
    if(!Array.isArray(values))return null;
    const p=values.map(probability);
    if(p.length!==actual.length||p.includes(null)||(p.length>1&&Math.abs(p.reduce((a,b)=>a+b,0)-1)>.001))return null;
    return p.reduce((sum,v,i)=>sum+(v-actual[i])**2,0);
  }
  function liveReport(records,fixtures,market,league='',zeroOnly=false,calculate=globalThis.MatchLabLive?.calculate){
    const result=checkpoints.map(checkpoint=>({checkpoint,count:0,done:0,n:0,errors:[0,0,0]}));
    if(!Object.hasOwn(pregameKeys,market))return result;
    const resultMap=new Map(fixtures.map(f=>[f.match_id,f]));
    const cached=new Map(),seen=new Set();
    for(const r of records){
      if(r?.source!=='PitchAPI'||typeof r.match_id!=='string'||!checkpoints.includes(r.checkpoint)||
        (league&&r.competition_id!==league)||(zeroOnly&&(r.home_goals!==0||r.away_goals!==0)))continue;
      const key=r.match_id+':'+r.checkpoint;
      if(seen.has(key))continue;
      const period=String(r.period??'').toUpperCase(),halftime=['HT','HALF_TIME'].includes(period);
      const minute=halftime?45:r.captured_minute, h=r.home_goals,a=r.away_goals;
      if(!Number.isInteger(h)||h<0||h>30||!Number.isInteger(a)||a<0||a>30||
        (r.checkpoint===45?!halftime:(!['1H','2H','FIRST_HALF','SECOND_HALF'].includes(period)||
          !Number.isInteger(minute)||minute<r.checkpoint||minute>r.checkpoint+4)))continue;
      seen.add(key);
      const out=result.find(x=>x.checkpoint===r.checkpoint);out.count++;
      const f=resultMap.get(r.match_id),final=f?.is_upcoming===false&&f.competition_id===r.competition_id?settled(f):null;
      if(!final||final[0]<h||final[1]<a)continue;
      out.done++;
      const signed=Date.parse(r.pregame?.as_of), kickoff=Date.parse(r.kickoff_utc), observed=Date.parse(r.observed_at);
      if(!(signed<=kickoff&&kickoff<=observed)||!calculate)continue;
      const [x,y]=final;
      const actual=market==='result'?[Number(x>y),Number(x===y),Number(x<y)]:
        [Number(market==='over35'?x+y>=4:market==='btts'?x>0&&y>0:x+y>0)];
      const cacheKey=[h,a,minute].join(':');
      if(!cached.has(cacheKey))cached.set(cacheKey,calculate({expected_home_goals:simpleTeamRate,expected_away_goals:simpleTeamRate},h,a,minute));
      const errors=[
        forecastError(pregameKeys[market].map(k=>r.pregame.probabilities?.[k]),actual),
        forecastError(liveVector(cached.get(cacheKey),market),actual),
        forecastError(liveVector(r.forecast,market),actual)
      ];
      if(errors.includes(null))continue;
      out.n++;errors.forEach((e,i)=>out.errors[i]+=e);
    }
    return result;
  }
  function coverageReport(archive,fixtures,league='',now=Date.now()){
    const start=Date.parse(archive?.coverage_started_at);
    if(!Number.isFinite(start)||!Number.isFinite(now)||start>now)return null;
    const since=Math.max(start,now-14*86400000),ids=new Set();
    for(const f of fixtures){
      if(typeof f.match_id!=='string'||(league&&f.competition_id!==league)||f.is_upcoming!==false||!settled(f))continue;
      const kickoff=Date.parse(f.kickoff_date_local+'T'+f.kickoff_time_local+':00+03:00');
      if(kickoff>=since&&kickoff<=now)ids.add(f.match_id);
    }
    return {since,rows:checkpoints.map(checkpoint=>{
      const captured=new Set(archive.rows.filter(r=>r?.source==='PitchAPI'&&r.checkpoint===checkpoint&&ids.has(r.match_id)&&
        Date.parse(r.observed_at)>=start).map(r=>r.match_id)).size;
      return {checkpoint,expected:ids.size,captured,missed:ids.size-captured};
    })};
  }
  function mount({el,esc,pct,data}){
    const panel=el('performancePanel'),mkt=el('performanceMarket'),league=el('performanceLeague');
    let liveArchive=null,pending=false;
    const liveMarket=el("livePerfMarket"),liveScore=el("livePerfScore");
    function table(headers,rows){
      return '<table class="table perf-table"><thead><tr>'+headers.map(t=>'<th scope="col">'+esc(t)+'</th>').join('')+
        '</tr></thead><tbody>'+rows.map(cols=>'<tr>'+cols.map((v,i)=>i===0?'<th scope="row">'+esc(v)+'</th>':'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')+'</tbody></table>';
    }
    function render(){
      if(panel.hidden||!data())return;
      const d=data();const keep=league.value;
      league.innerHTML='<option value="">Tümü</option>'+d.competitions.map(c=>'<option value="'+esc(c.id)+'">'+esc(c.name)+'</option>').join('');
      league.value=keep;
      const selected=d.fixtures.filter(f=>!league.value||f.competition_id===league.value);
      const chosen=mkt.value,s=summarize(selected,chosen);
      const number=n=>n.toLocaleString('tr-TR');
      const brier=v=>v===null?'—':v.toLocaleString('tr-TR',{minimumFractionDigits:4,maximumFractionDigits:4});
      const p=(x,n)=>n?pct(x/n):'—';
      el('performanceOverview').innerHTML=table(['Pazar','Maç','İsabet','Brier'],Object.entries(markets).map(([k,label])=>{
        const o=k===chosen?s:summarize(selected,k);
        return [label,number(o.n),p(o.hits,o.n),brier(o.brier)];
      }));
      const note={result:'En yüksek 1X2 olasılığı ile gerçek maç sonucu karşılaştırılır.',
        over35:'İsabet, modelin %50 eşiğinde Üst/Alt kararına göre ölçülür. Aşağıda Üst olayı ölçülür.',
        btts:'İsabet, modelin %50 eşiğinde Var/Yok kararına göre ölçülür. Aşağıda KG Var olayı ölçülür.',
        range23:'Toplam golün 2 veya 3 olma olasılığı.',
        range45:'Toplam golün 4 veya 5 olma olasılığı.',
        scores:'İsabet, gerçek skorun üç skor içinde yer almasıdır. Kalibrasyon üç skorun toplam olasılığına bakar.'};
      el('performanceNote').textContent=markets[chosen]+': '+note[chosen]+
        (!s.n?' Bu filtrede değerlendirilebilir maç yok.':s.n<30?' Örnek az; kesin yorum yapılmaz.':'');
      const binary=chosen==='over35'||chosen==='btts';
      const baseline=chosen==='over35'?1-s.eventRate:s.eventRate;
      const history=historicalBaseline(selected,chosen);
      const avg=s.n?s.bins.reduce((sum,bin)=>sum+bin.sumP,0)/s.n:null;
      el('performanceBaseline').textContent=history?
        (s.n?`Ort. tahmin ${pct(avg)} · Gerçekte ${pct(s.eventRate)} (${Math.round(s.eventRate*s.n)}/${s.n}). Bu aralıklarda %50 eşiğiyle ölçülen isabet yanıltıcı olabilir; Brier’ı karşılaştır. `:'')+
        (history.n?`Aynı ${number(history.n)} maçta Brier: V3 ${brier(history.modelBrier)} · Önceki günlerin gol sıklığı ${brier(history.baselineBrier)}. Düşük daha iyi.`:
          'Kıyas için önceki günlerden en az 30 geçerli maç gerekir.'):
        binary&&s.n?`Basit kıyas: Her maça “${chosen==='over35'?'3,5 Alt':'KG Var'}” denseydi isabet ${pct(baseline)} olurdu. Bu da aynı geçmiş maçlarda ölçüldü.`:'';
      el('performanceBins').innerHTML=s.n?table(['Tahmin bandı','Maç','Ort. tahmin','Gerçek oran'],s.bins.map((v,i)=>[v,i])
        .filter(([v])=>v.n).map(([v,i])=>[
          '%'+(i*10)+'–'+((i+1)*10),number(v.n)+(v.n<30?' *':''),p(v.sumP,v.n),p(v.sumY,v.n)
        ])):'';
      el('performanceBreakdown').hidden=Boolean(league.value);
      if(!league.value)el('performanceLeagues').innerHTML=table(['Lig','Maç','İsabet','Brier'],
        d.competitions.map(c=>{
          const o=summarize(d.fixtures.filter(f=>f.competition_id===c.id),chosen);
          return [c.name,number(o.n)+(o.n&&o.n<30?' *':''),p(o.hits,o.n),brier(o.brier)];
        }));
      else el('performanceLeagues').replaceChildren();
    }
    function renderHistory(){
      if(panel.hidden||!data()||liveArchive===null)return;
      const archiveRows=liveArchive.rows;
      const coverage=coverageReport(liveArchive,data().fixtures,league.value);
      const coverView=el('liveCoverage');
      const since=coverage&&new Date(coverage.since).toLocaleString('tr-TR',{timeZone:'Europe/Istanbul',dateStyle:'short',timeStyle:'short'});
      coverView.textContent=coverage?
        `Başlangıç: ${since} TSİ${coverage.rows[0].expected?'':' · Bu aralıkta henüz sonuçlanmış uygun maç yok.'}`:
        'İlk kapsama kaydı henüz yayımlanmadı.';
      if(coverage?.rows[0].expected)coverView.insertAdjacentHTML('beforeend',table(['Kontrol','Beklenen','Yakalanan','Kaçan'],coverage.rows.map(
        x=>[checkpointLabel(x.checkpoint),x.expected,x.captured,x.missed])));
      const view=el('performanceArchive'),metricView=el('livePerfMetrics');
      const r=liveReport(archiveRows,data().fixtures,liveMarket.value,league.value,liveScore.value==='zero');
      const count=r.reduce((n,x)=>n+x.count,0),paired=r.reduce((n,x)=>n+x.n,0);
      view.textContent=!archiveRows.length?'Henüz doğrulanmış canlı tahmin kaydı yok.':
        !count?'Bu lig ve skor filtresinde canlı kayıt yok.':
        !paired?'Kayıt var; henüz sonucu belli ve üç tahmini de karşılaştırılabilir kayıt yok.':
        'Üç yöntem her kontrol anında aynı tamamlanmış maçlar üzerinden ölçülür.';
      if(!count){metricView.replaceChildren();return;}
      const avg=(sum,n)=>n?(sum/n).toLocaleString('tr-TR',{minimumFractionDigits:4,maximumFractionDigits:4}):'—';
      metricView.innerHTML=table(['Kontrol','Kayıt','Bitmiş','Ortak maç'],r.map(x=>[checkpointLabel(x.checkpoint),x.count,x.done,x.n+(x.n>0&&x.n<30?' *':'')]))+
        (paired?table(['Kontrol · Brier','Maç önü V3','Skor/dakika','Canlı V3'],r.map(x=>[checkpointLabel(x.checkpoint),...x.errors.map(s=>avg(s,x.n))])):
          '<p class="muted">Maç önü olasılığı maçtan önce kaydedilmemişse ilgili kayıt kıyasa girmez.</p>')+
        (r.some(x=>x.n>0&&x.n<30)?'<p class="muted">* 30’dan az maç: model üstünlüğü çıkarılmaz.</p>':'');
    }
    async function history(){
      if(liveArchive!==null){renderHistory();return;}
      if(pending||!data())return;
      pending=true;
      try{
        const r=await fetch('https://raw.githubusercontent.com/Landtower/V3-Ensemble-Prediction-Engine/live-feed/prediction-history.json',{cache:'no-store',signal:AbortSignal.timeout(10000)});
        if(!r.ok)throw Error('history');
        const archive=await r.json();
        if(archive.version!==1||!Array.isArray(archive.rows))throw Error('history schema');
        liveArchive=archive;renderHistory();
      }catch{el('performanceArchive').textContent='Arşiv henüz yayımlanmadı veya şu an erişilemiyor.';el('liveCoverage').textContent='Kapsama kaydına erişilemiyor.';}
      finally{pending=false;}
    }
    mkt.onchange=render;
    league.onchange=()=>{render();renderHistory();};
    liveMarket.onchange=renderHistory;
    liveScore.onchange=renderHistory;
    return {enter(){panel.hidden=false;render();history();},leave(){panel.hidden=true;},render(){render();if(!panel.hidden)history();}};
  }
  globalThis.MatchLabPerformance={summarize,row,historicalBaseline,liveReport,coverageReport,mount};
})();
