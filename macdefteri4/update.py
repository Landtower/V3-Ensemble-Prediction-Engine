from pathlib import Path
import os,urllib.request,json,tempfile,shutil,subprocess,sys
root=Path(__file__).resolve().parent
repo='Landtower/V3-Ensemble-Prediction-Engine'
with tempfile.TemporaryDirectory(dir=root) as d:
 w=Path(d)
 with urllib.request.urlopen('https://api.github.com/repos/'+repo+'/commits/main',timeout=40) as f:sha=json.load(f)['sha']
 for n,p in dict(pred='predictions/ensemble_v3_1_2627',half='predictions/first_half_walk_forward_2627',stats='processed/team_match_stats_2627',fix='processed/fixtures_2627').items():
  urllib.request.urlretrieve('https://raw.githubusercontent.com/'+repo+'/'+sha+'/data/'+p+'.csv',w/n)
 shutil.copy(root/'page',w)
 shutil.copy(root/'form.py',w)
 shutil.copy(root/'league.py',w)
 subprocess.run([sys.executable,'-X','utf8',root/'build.py'],cwd=w,check=True)
 os.replace(w/'MacDefteri4.html',root/'MacDefteri4.html')
 print('Güncellendi',sha)
