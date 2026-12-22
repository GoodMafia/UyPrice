"""Проверка двух алгоритмов с двумя обучающими выборками. Python 3.12 и Node 18+."""
from pathlib import Path
from datetime import date
import csv, io, json, math, statistics, subprocess, sys

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/"holdout"
COLUMNS="key,listed_on,district,rooms,area,floor,total_floors,market,house_type,repairs,price_usd".split(",")
PROBE="""
const {payload,flats,ref} = JSON.parse(require('node:fs').readFileSync(0,'utf8'));
const makeEngine = require('./src/engine.js');
const engine = makeEngine(payload);
const control = makeEngine({...payload,model:{...payload.model,coef:ref.coef},cat:ref.cat});
process.stdout.write(JSON.stringify(flats.map(f=>({
    invalid:engine.check(f),cat:engine.predict(f,'cat'),linear:engine.predict(f,'linear'),
    olx_linear:control.predict(f,'linear'),olx_cat:control.predict(f,'cat'),
    weak:engine.support(f)?.weak
}))));
"""
def profile(f):
    return (f['district'],f['rooms'],round(f['area'],2),f['floor'],f['height'])

def run(path,output):
    if output.resolve()==path.resolve():
        raise ValueError("Используй разные имена входного и выходного файлов.")
    text=path.read_text(encoding='utf-8-sig')
    delimiter=";" if ";" in text.splitlines()[0] else ","
    src=csv.DictReader(io.StringIO(text),delimiter=delimiter)
    if set(src.fieldnames or [])!=set(COLUMNS):
        raise ValueError("Сохрани названия полей из holdout/new_olx.csv.")
    rows=list(src)
    if not rows:
        print("Пока нет наблюдений. Заполни копию шаблона новыми объявлениями OLX.")
        return
    doc=(ROOT/'dist/index.html').read_text(encoding='utf-8')
    payload=json.loads(doc.split('<script type="application/json" id="payload">')[1].split('</script>')[0])
    historical={(payload['districts'][i],n,round(a,2),f,h) for i,n,a,f,h,_,_ in payload['listings']}
    flats=[];actual=[];keys=set();seen=set();flags=[]
    for i,raw in enumerate(rows,2):
        try:
            row={k:v.strip() for k,v in raw.items()}
            key=row['key']
            if not key or key in keys or not key.isalnum():raise ValueError("Для каждой строки нужен уникальный буквенно-цифровой код.")
            keys.add(key)
            when=date.fromisoformat(row['listed_on'])
            if when<=date.fromisoformat(payload['model']['prepared']) or when>date.today():
                raise ValueError("Нужна дата публикации после фиксации модели и не позднее сегодняшнего дня.")
            if row['market'] not in ('Вторичный рынок','Новостройки'):raise ValueError('Проверь market.')
            number=lambda s:float(s.replace(',','.').replace(' ',''))
            f=dict(district=row['district'].removesuffix(' район'),rooms=int(row['rooms']),area=number(row['area']),
                   floor=int(row['floor']),height=int(row['total_floors']),house=row['house_type'] or 'не указан',
                   repair=row['repairs'] or 'не указан',isNew=row['market']=='Новостройки')
            p=number(row['price_usd'])
            if not math.isfinite(p) or p<=0 or not math.isfinite(f['area']):raise ValueError('Цена и площадь должны быть положительными числами.')
            if not 1<=f['rooms']<=5:raise ValueError('Укажи от 1 до 5 комнат.')
            flags.append((profile(f) in historical,profile(f) in seen))
            seen.add(profile(f))
            flats.append(f);actual.append(p)
        except Exception as exc:
            raise ValueError(f"Проверь строку {i}. {exc}") from exc
    # Ни цена, ни код, ни дата из новой таблицы в движок прогноза не передаются.
    ref=json.loads((BASE/'olx_reference.json').read_text(encoding='utf-8'))
    result=subprocess.run(['node','-e',PROBE],input=json.dumps(dict(payload=payload,flats=flats,ref=ref)),
                          cwd=ROOT,capture_output=True,check=True,encoding='utf-8')
    values=json.loads(result.stdout)
    records=[]
    for i,(row,p,v,(old,dup)) in enumerate(zip(rows,actual,values,flags),2):
        if v['invalid']:raise ValueError(f"Строка {i} вне области применения. Проверь поле {v['invalid']}.")
        r=dict(key=row['key'].strip(),price_usd=p,weak=v['weak'],profile_seen_in_training=old,
               profile_repeated_in_test=dup)
        for name in ['olx_linear','linear','olx_cat','cat']:
            r[name+'_usd']=round(v[name],2)
            r[name+'_ape']=round(100*abs(v[name]-p)/p,5)
        records.append(r)
    with output.open('x',encoding='utf-8-sig',newline='') as fp:
        w=csv.DictWriter(fp,fieldnames=records[0].keys())
        w.writeheader()
        w.writerows(records)
    for title,subset in [('Вся новая таблица',records),
                         ('Без совпавших профилей',[r for r in records if not (r['profile_seen_in_training'] or r['profile_repeated_in_test'])])]:
        print(title,len(subset))
        if subset:
            for name in ('linear','cat'):
                old=statistics.median(r['olx_'+name+'_ape'] for r in subset)
                md=statistics.median(r[name+'_ape'] for r in subset)
                print(f'{name}    MdAPE на OLX. Обучение на OLX {old:.2f}% | на трёх площадках {md:.2f}% | сдвиг {md-old:+.2f} п. п.')
    print("Совпадение профилей само по себе не доказывает повтор объявления. Проверь пометки вручную.")
    print("Результаты записаны в",output)

if __name__=='__main__':
    run(Path(sys.argv[1]) if len(sys.argv)>1 else BASE/'new_olx.csv',
        Path(sys.argv[2]) if len(sys.argv)>2 else BASE/'results.csv')
