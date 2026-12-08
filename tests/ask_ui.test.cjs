const test=require('node:test'),assert=require('node:assert/strict');
require('../ui/ask.js');
require('../ui/live.js');
const {answer}=globalThis.MatchLabAsk;
const f={home_team:'Galatasaray',away_team:'Çaykur Rizespor',expected_home_goals:1.5,expected_away_goals:1,
  prob_home_win:'.6',prob_draw:'.23',prob_away_win:'.17',prob_over_0_5:'.9',prob_over_1_5:'.72',prob_over_3_5:'.26',
  prob_over_5_5:'.04',prob_btts_yes:'.55',top_scores:[{score:'1-0',probability:'.12'}]};
const before={mode:'prematch',fixture:f,timestamp:'2026-12-08T11:35:00Z'};
test('predictions come from supplied V3 fields and no invented probabilities',()=>{
  assert.match(answer('Kim kazanır?',before).text,/Galatasaray %60/);
  assert.match(answer('3.5 üst?',before).text,/3,5 Üst: %26/);
  assert.match(answer('2–3 gol?',before).text,/%46/);
  assert.match(answer('4-5 gol?',before).text,/%22/);
  assert.match(answer('KG var mı?',before).text,/%55/);
  assert.match(answer('en olası skor?',before).text,/1–0 %12/);
  assert.match(answer('İlk on bir?',before).text,/doğrulanmış ilk 11/);
  assert.match(answer('3.5 üst?',{...before,fixture:{...f,prob_over_3_5:null}}).text,/tahmin yok/);
  assert.match(answer('Bahis oranı?',before).text,/bahis şirketi fiyatı vermiyorum/);
});
test('live xG and V3 expectation are kept separate and stale observations blocked',()=>{
  const obs={observed_at:'2026-12-08T20:00:00Z',period:'2H',home_goals:2,away_goals:1,context:{xg:[.7,.4]}};
  const ts=Date.parse(obs.observed_at);
  const prediction=globalThis.MatchLabLive.calculate(f,2,1,60);
  const context={mode:'live',observation:obs,fixture:f,prediction,minute:60};
  assert.match(answer('Bir gol daha çıkar mı?',context,ts).text,/%56,5/);
  assert.match(answer('İlk gol ihtimali neden değişti?',context,ts).text,/Önceki doğrulanmış tahmin bu oturumda yok/);
  assert.match(answer('Canlı xG?',context,ts).text,/0,7 – 0,4/);
  assert.match(answer('Canlı xG?',{...context,observation:{...obs,context:{}}},ts).text,/doğrulanmış canlı xG/i);
  assert.match(answer('Sonraki gol?',context,ts+361000).text,/güncel değil/);
  assert.match(answer('Sonraki gol?',{...context,mode:'manual'},ts).source,/Elle girilen senaryo/);
  assert.ok(prediction.nextGoal<1);
});

test('follow-up questions stay within the previous explicitly selected market',()=>{
  const {followUp}=globalThis.MatchLabAsk;
  assert.equal(followUp('Peki alt?','3.5 üst'),'3,5 Alt ihtimali?');
  assert.equal(followUp('Peki yok?','KG var mı?'),'KG Yok ihtimali?');
  assert.equal(followUp('Peki alt?','Kim kazanır?'),'Peki alt?');
  assert.match(answer(followUp('Peki alt?','3,5 üst?'),before).text,/3,5 Alt: %74/);
  assert.match(answer(followUp('Peki yok?','KG Var?'),before).text,/^KG Yok: %45/);
});
test('live change compares only distinct, ordered observations of the same confirmed fixture',()=>{
  const {captureObservation}=globalThis.MatchLabLive;
  const memory=new Map(),fixture={...f,match_id:'f1'};
  const a={id:'r1',kickoff_utc:'2026-12-08T19:30:00Z',observed_at:'2026-12-08T20:00:00Z',period:'1H',minute:30,home_goals:0,away_goals:0};
  const b={...a,observed_at:'2026-12-08T20:05:00Z',minute:35,home_goals:1};
  assert.equal(captureObservation(memory,a,fixture).previous,null);
  assert.equal(captureObservation(memory,a,fixture).previous,null);
  const saved=captureObservation(memory,b,fixture);
  assert.equal(saved.previous.observation,a);
  assert.equal(captureObservation(memory,a,fixture),null);
  assert.equal(captureObservation(memory,{...b,id:'other'},fixture).previous,null);
  const context={mode:'live',fixture,prediction:saved.prediction,observation:b,minute:35,previous:saved.previous};
  assert.match(answer('Ne değişti?',context,Date.parse(b.observed_at)).text,/30\. dakika, 0–0 → Şimdi: 35\. dakika, 1–0/);
  assert.match(answer('Ne değişti?',context,Date.parse(b.observed_at)).text,/3,5 Üst: %.* → %/);
  assert.match(answer('Ne değişti?',{...context,mode:'manual'},Date.parse(b.observed_at)).text,/iki farklı doğrulanmış/);
});
