const {test}=require('node:test');
const assert=require('node:assert/strict');
require('../ui/performance.js');
const {summarize}=globalThis.MatchLabPerformance;
const {capture}=require('../scripts/archive_live_predictions.cjs');
const f={match_id:'one',has_prediction:true,is_upcoming:true,competition_id:'ENG-CHAMPIONSHIP',kickoff_date_local:'2026-12-08',
  home_team:'Team A',away_team:'Team B',expected_home_goals:1.9,expected_away_goals:0.9,
  actual_home_goals:'3',actual_away_goals:'1',prob_over_3_5:'0.6',prob_btts_yes:'0.8',
  prob_home_win:'0.7',prob_draw:'0.2',prob_away_win:'0.1',
  top_scores:[{score:'3-1',probability:0.12},{score:'1-0',probability:0.11},{score:'2-1',probability:0.10}]};
test('rolling tests count only observed outcomes and valid forecasts; 60 belongs to the 60–70 bin',()=>{
  const s=summarize([f,{...f,actual_home_goals:''},{...f,prob_over_3_5:''}], 'over35');
  assert.equal(s.n,1); assert.equal(s.hits,1); assert.equal(s.bins[6].n,1);
  assert.ok(Math.abs(s.brier-.16)<1e-10);
  assert.equal(summarize([{...f,actual_home_goals:0,actual_away_goals:0}], 'btts').hits,0);
  assert.equal(summarize([f], 'scores').hits,1);
  assert.equal(summarize([{...f,top_scores:[]}], 'scores').n,0);
  assert.equal(summarize([f], 'result').hits,1);
});
test('first fresh real capture in a checkpoint is frozen, while absence is not backfilled',()=>{
  const now='2026-12-08T20:19:45Z';
  const r={id:'m_one',competition_id:f.competition_id,home_team:f.home_team,away_team:f.away_team,kickoff_utc:'2026-12-08T19:45:00Z',
    observed_at:now,minute:32,period:'1H',home_goals:1,away_goals:0};
  const d={fixtures:[{...f,actual_home_goals:'',actual_away_goals:''}],generated_at_utc:'2026-12-08T10:35:00Z'};
  const feed={version:1,generated_at:now,matches:[r]};
  const first=capture(feed,d,{version:1,rows:[]},Date.parse(now));
  assert.equal(first.rows.length,1);assert.equal(first.rows[0].checkpoint,30);
  assert.equal(first.rows[0].captured_minute,32);
  const updated=capture({...feed,matches:[{...r,minute:33,home_goals:2}]},d,first,Date.parse(now));
  assert.equal(updated.rows[0].home_goals,1);
  assert.equal(capture({...feed,matches:[{...r,minute:54,period:'2H'}]},d,first,Date.parse(now)).rows.length,1);
  assert.equal(capture(feed,d,{version:1,rows:[]},Date.parse(now)+7*60000).rows.length,0);
  const devre=capture({...feed,matches:[{...r,minute:45,period:'HT',context:{xg:[0.6,0.2]}}]},d,first,Date.parse(now));
  assert.equal(devre.rows.at(-1).checkpoint,45);
  assert.deepEqual(devre.rows.at(-1).context.xg,[.6,.2]);
  assert.equal(capture(feed,{...d,fixtures:[{...f,is_upcoming:false}]},{version:1,rows:[]},Date.parse(now)).rows.length,0);
});

test('goal ranges use disjoint outcomes and reject missing or inverted cumulative probabilities',()=>{
  const {row}=globalThis.MatchLabPerformance;
  const goals=(h,a)=>({...f,actual_home_goals:h,actual_away_goals:a,prob_over_1_5:'0.8',prob_over_3_5:'0.35',prob_over_5_5:'0.09'});
  for(const n of [0,1,2,3,4,5,6]){
    assert.equal(row(goals(n,0),'range23').actual,Number(n===2||n===3));
    assert.equal(row(goals(n,0),'range45').actual,Number(n===4||n===5));
  }
  assert.ok(Math.abs(row(goals(2,0),'range23').p-.45)<1e-10);
  assert.ok(Math.abs(row(goals(4,0),'range45').p-.26)<1e-10);
  assert.equal(row({...goals(2,0),prob_over_1_5:null},'range23'),null);
  assert.equal(row({...goals(2,0),prob_over_5_5:'.4'},'range45'),null);
  assert.equal(row(goals(2,0),'unknown'),null);
});
test('goal range baseline uses prior dates only, not order or outcomes on the same day',()=>{
  const {historicalBaseline}=globalThis.MatchLabPerformance;
  const make=(day,h)=>({...f,kickoff_date_local:'2026-12-0'+day,actual_home_goals:h,actual_away_goals:0,
    prob_over_1_5:'.8',prob_over_3_5:'.4'});
  const a=make(1,2),b=make(2,0),c=make(2,2),d=make(3,1);
  const r=historicalBaseline([d,b,a,c],'range23',1);
  assert.equal(r.n,3);
  assert.ok(Math.abs(r.baselineBrier-(1+0+(2/3)**2)/3)<1e-10);
  assert.ok(Math.abs(r.modelBrier-(.4**2+.6**2+.4**2)/3)<1e-10);
  assert.equal(historicalBaseline([a,b,c],'range23',2).n,0);
});

test('archive freezes pre-kickoff V3 probabilities, never promotes a post-kickoff snapshot',()=>{
  const now='2026-12-08T20:18:00Z', kickoff='2026-12-08T19:45:00Z';
  const r={id:'m',competition_id:f.competition_id,home_team:f.home_team,away_team:f.away_team,kickoff_utc:kickoff,
    observed_at:now,minute:33,period:'1H',home_goals:0,away_goals:0};
  const d={fixtures:[{...f,prob_over_0_5:'.9'}],generated_at_utc:'2026-12-08T19:30:00Z'};
  const history=capture({version:1,generated_at:now,matches:[r]},d,{version:1,rows:[]},Date.parse(now));
  assert.equal(history.rows[0].pregame.probabilities.prob_over_0_5,.9);
  assert.equal(history.rows[0].kickoff_utc,kickoff);
  const late='2026-12-08T20:53:00Z',lateFeed={version:1,generated_at:late,matches:[{...r,observed_at:late,minute:60,period:'2H'}]};
  const changed={...d,generated_at_utc:now,fixtures:[{...d.fixtures[0],prob_over_0_5:'.72'}]};
  assert.equal(capture(lateFeed,changed,history,Date.parse(late)).rows[1].pregame.probabilities.prob_over_0_5,.9);
  assert.equal(capture(lateFeed,changed,{version:1,rows:[]},Date.parse(late)).rows[0].pregame,undefined);
});
test('live report pairs forecasts on identical matches and handles 0–0, stale legacy and missing outcomes',()=>{
  const {liveReport}=globalThis.MatchLabPerformance;
  const final={...f,is_upcoming:false,actual_home_goals:1,actual_away_goals:0};
  const saved={source:'PitchAPI',match_id:'one',checkpoint:30,competition_id:f.competition_id,
    observed_at:'2026-12-08T20:18:00Z',kickoff_utc:'2026-12-08T19:45:00Z',
    captured_minute:33,period:'1H',home_goals:0,away_goals:0,
    pregame:{as_of:'2026-12-08T19:30:00Z',probabilities:{prob_over_0_5:.9,prob_over_3_5:.6}},
    forecast:{over:[.8,.5,.3,.1]}};
  const legacy={...saved,match_id:'two',pregame:undefined};
  const notDone={...saved,match_id:'three'};
  const nonzero={...saved,match_id:'four',home_goals:1};
  const manual={...saved,match_id:'fake',source:'manual'};
  const records=[saved,saved,legacy,notDone,nonzero,manual];
  const fixtures=[final,{...final,match_id:'two'},{...final,match_id:'four'}];
  const r=liveReport(records,fixtures,'goal',f.competition_id,true)[0];
  assert.deepEqual([r.count,r.done,r.n],[3,2,1]);
  assert.ok(Math.abs(r.errors[0]-.01)<1e-10);
  assert.ok(Math.abs(r.errors[1]-Math.exp(-2*2.7*57/90))<1e-10);
  assert.ok(Math.abs(r.errors[2]-.04)<1e-10);
  assert.equal(liveReport(records,fixtures,'goal')[0].n,2);
  assert.equal(liveReport(records,fixtures,'goal','not-existing')[0].count,0);
  assert.equal(liveReport(records,fixtures,'btts')[0].n,0);
  assert.equal(liveReport([{...saved,checkpoint:45}],fixtures,'goal')[1].count,0);
});

test('coverage starts at first upgraded feed and counts completed eligible fixtures only',()=>{
  const {coverageReport}=globalThis.MatchLabPerformance;
  const now=Date.parse('2026-12-09T00:00Z'), started='2026-12-08T12:05:00Z';
  const final={...f,is_upcoming:false,kickoff_time_local:'21:00'};
  const before={...final,match_id:'before',kickoff_time_local:'15:00'};
  const blank={...final,match_id:'blank',kickoff_time_local:''};
  const notDone={...final,match_id:'future',is_upcoming:true};
  const other={...final,match_id:'other',competition_id:'z'};
  const hit={match_id:final.match_id,checkpoint:30,source:'PitchAPI',observed_at:'2026-12-08T18:30Z'};
  const old={...hit,checkpoint:60,observed_at:'2026-12-08T11:30Z'};
  const manual={...hit,checkpoint:75,source:'manual'};
  const result=coverageReport({coverage_started_at:started,rows:[hit,hit,old,manual]},[final,before,blank,notDone,other],final.competition_id,now);
  assert.deepEqual(result.rows.map(x=>[x.expected,x.captured,x.missed]),[[1,1,0],[1,0,1],[1,0,1],[1,0,1]]);
  assert.equal(coverageReport({rows:[hit]},[final],'',now),null);
  const idle=capture({version:1,generated_at:new Date(now).toISOString(),matches:[]},null,{version:1,rows:[]},now);
  assert.equal(idle.coverage_started_at,new Date(now).toISOString());
  assert.equal(capture({},null,idle,now+1000).coverage_started_at,idle.coverage_started_at);
});
