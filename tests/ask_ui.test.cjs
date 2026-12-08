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
  assert.match(answer('İlk gol ihtimali neden değişti?',context,ts).text,/Önceki tahmin burada kayıtlı/);
  assert.match(answer('Canlı xG?',context,ts).text,/0,7 – 0,4/);
  assert.match(answer('Canlı xG?',{...context,observation:{...obs,context:{}}},ts).text,/doğrulanmış canlı xG/i);
  assert.match(answer('Sonraki gol?',context,ts+361000).text,/güncel değil/);
  assert.match(answer('Sonraki gol?',{...context,mode:'manual'},ts).source,/Elle girilen senaryo/);
  assert.ok(prediction.nextGoal<1);
});
