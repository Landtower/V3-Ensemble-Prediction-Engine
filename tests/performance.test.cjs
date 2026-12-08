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
