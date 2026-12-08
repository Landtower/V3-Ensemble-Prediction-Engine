'use strict';

require('../ui/live.js');
const fs = require('node:fs');
const {calculate,findFixture,activeRows} = globalThis.MatchLabLive;
const checkpoints=[30,60,75];
const maxRecords=20000;
const pregameFields=['prob_home_win','prob_draw','prob_away_win','prob_btts_yes','prob_over_0_5','prob_over_3_5'];
function freezePregame(f,dashboard,kickoff){
  const signed=Date.parse(dashboard.generated_at_utc);
  if(!Number.isFinite(signed)||signed>Date.parse(kickoff))return null;
  const probabilities=Object.fromEntries(pregameFields.flatMap(key=>{
    const x=f[key],n=Number(x);
    return x!=null&&String(x).trim()!==''&&Number.isFinite(n)&&n>=0&&n<=1?[[key,n]]:[];
  }));
  return Object.keys(probabilities).length?{as_of:dashboard.generated_at_utc,probabilities}:null;
}
function capture(feed,dashboard,history,now=Date.now()){
  if(history.version!==1||!Array.isArray(history.rows))throw Error('Invalid existing archive; not overwritten.');
  const rows=history.rows.slice(),seen=new Set(rows.map(r=>r.match_id+':'+r.checkpoint));
  const priorByMatch=new Map(rows.filter(r=>r.pregame?.as_of).map(r=>[r.match_id,r.pregame]));
  const fixtures=dashboard?.fixtures;
  const coverage_started_at=Number.isFinite(Date.parse(history.coverage_started_at))?
    history.coverage_started_at:new Date(now).toISOString();
  if(!Array.isArray(fixtures)||fixtures.length===0)return {version:1,coverage_started_at,rows};
  for(const r of activeRows(feed,now)??[]){
    const period=String(r.period??'').toUpperCase();
    const ht=period==='HT'||period==='HALF_TIME';
    const available=ht?[45]:['1H','2H','FIRST_HALF','SECOND_HALF'].includes(period)
      ?checkpoints.filter(m=>r.minute>=m&&r.minute<=m+4):[];
    if(!available.length || !(Date.parse(r.kickoff_utc)<=Date.parse(r.observed_at)))continue;
    const f=findFixture(r,fixtures);
    if(!f||f.is_upcoming!==true)continue;
    for(const checkpoint of available){
      const key=f.match_id+':'+checkpoint;
      if(seen.has(key))continue;
      const p=calculate(f,r.home_goals,r.away_goals,ht?45:r.minute,{period,calibration:dashboard.live_calibration});
      if(!p)continue;
      const pregame=priorByMatch.get(f.match_id)??freezePregame(f,dashboard,r.kickoff_utc);
      if(pregame)priorByMatch.set(f.match_id,pregame);
      rows.push({checkpoint,match_id:f.match_id,competition_id:f.competition_id,observed_at:r.observed_at,
        kickoff_utc:r.kickoff_utc,...(pregame?{pregame}:{}),
        captured_minute:r.minute,period,home_goals:r.home_goals,away_goals:r.away_goals,
        source:'PitchAPI',forecast_snapshot:dashboard.generated_at_utc,
        model:p.calibrated?'halftime_pilot':'score_time',forecast:p,
        pregame_rates:[Number(f.expected_home_goals),Number(f.expected_away_goals)],
        context:r.context??{}});
      seen.add(key);
    }
  }
  return {version:1,coverage_started_at,rows:rows.slice(-maxRecords)};
}
if(require.main===module){
  const [snapshot,data,out]=process.argv.slice(2);
  const read=p=>JSON.parse(fs.readFileSync(p,'utf8'));
  const prev=fs.existsSync(out)?read(out):{version:1,rows:[]};
  const f=read(snapshot);
  const d=f.matches?.length?read(data):null;
  const merged=capture(f,d,prev);
  if(!fs.existsSync(out)||merged.coverage_started_at!==prev.coverage_started_at||merged.rows.length!==prev.rows.length||
    JSON.stringify(merged.rows.at(-1))!==JSON.stringify(prev.rows.at(-1))){
    fs.writeFileSync(out,JSON.stringify(merged)+'\n');
  }
}
module.exports={capture};
