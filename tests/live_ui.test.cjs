const test = require('node:test');
const assert = require('node:assert/strict');
require('../ui/live.js');
const {calculate,findFixture,activeRows} = globalThis.MatchLabLive;
const fixture = {expected_home_goals:1.5, expected_away_goals:1.2, competition_id:'UEFA-CHAMPIONS-LEAGUE',
  kickoff_date_local:'2026-12-08',home_team:'AEK Athens',away_team:'Galatasaray',has_prediction:true};
test('goals already scored cannot be undone and both teams scoring is settled',()=>{
  const p=calculate(fixture,3,1,70);
  assert.equal(p.btts,1);
  assert.equal(p.over[3],1);
  assert.ok(p.over[4]<1);
  assert.ok(p.scores.every(s=>Number(s.score.split('–')[0])>=3));
  assert.ok(Math.abs(p.home+p.draw+p.away-1)<1e-12);
});
test('missing rates, invalid minute and minute 90 do not generate false certainty',()=>{
  assert.equal(calculate({...fixture,expected_away_goals:''},0,0,75),null);
  assert.equal(calculate(fixture,0,0,90),null);
  assert.equal(calculate(fixture,-1,0,30),null);
  assert.ok(calculate(fixture,1,0,70).home>calculate(fixture,1,0,15).home);
});
test('only one verified fixture link and a recent match snapshot qualify',()=>{
  const r={...fixture,home_team:'AEK',away_team:'Galatasaray SK', kickoff_utc:'2026-12-08T20:00:00Z',
    observed_at:'2026-12-08T20:40:00Z'};
  assert.equal(findFixture(r,[fixture]),fixture);
  assert.equal(findFixture(r,[fixture,fixture]),null);
  const f={version:1,generated_at:r.observed_at,matches:[r]};
  assert.deepEqual(activeRows(f,Date.parse('2026-12-08T20:42:00Z')),[r]);
  assert.deepEqual(activeRows(f,Date.parse('2026-12-08T20:47:00Z')),[]);
  assert.equal(activeRows(f,Date.parse('2026-12-08T21:10:00Z')),null);
});
test('learned halftime factors are used only in validated competitions and future fixtures',()=>{
  const calibration={version:1,phase:'halftime',last_training_date:'2026-12-06',
    competition_ids:['ENG-CHAMPIONSHIP'],factors:[1.15,1.14]};
  const supported={...fixture,competition_id:'ENG-CHAMPIONSHIP'};
  const options={period:'HT',calibration};
  assert.equal(calculate(supported,0,0,45,options).calibrated,true);
  assert.ok(calculate(supported,0,0,45,options).over[3]>calculate(supported,0,0,45).over[3]);
  for(const [f,m,o] of [[fixture,45,options],[supported,45,{...options,period:'1H'}],
      [supported,60,options],[{...supported,kickoff_date_local:'2026-12-06'},45,options]]){
    assert.equal(calculate(f,0,0,m,o).calibrated,false);
  }
});

test('cards distinguish stale feed, unverified rows, no model and unmatched fixtures from ready',()=>{
  const {cards}=globalThis.MatchLabLive;
  const r={...fixture,id:'m1',kickoff_utc:'2026-12-08T20:00:00Z',observed_at:'2026-12-08T20:30:00Z',
    home_goals:0,away_goals:0,minute:30,period:'1H'};
  const feed={version:1,generated_at:r.observed_at,matches:[r],unavailable_matches:[{...r,id:'m2',reason:'source_error'}]};
  const now=Date.parse(r.observed_at)+10_000;
  assert.deepEqual(cards(feed,[fixture],now).map(x=>x.reason),['ready','source_error']);
  assert.equal(cards(feed,[],now)[0].reason,'unmatched');
  assert.equal(cards(feed,[{...fixture,has_prediction:false}],now)[0].reason,'no_model');
  assert.equal(cards(feed,[fixture],now+360_000)[0].reason,'delayed');
  assert.deepEqual(cards(feed,[fixture],now+1080_000).map(x=>x.reason),['delayed','delayed']);
});
