# %% [markdown]
# # UyPrice 8 · Одна квартира, пять алгоритмов
# Запускай блоки сверху вниз из корня проекта. Внешние запросы не нужны. Рядом с ноутбуком есть lab.py с тем же содержимым. Внизу можно поменять координаты и проверить два разных адреса.
# %% [markdown]
# ## 1. Посмотрим на данные
# В каждой строке своя заявленная цена. Посчитай, насколько среднее зависит от дорогих квартир.
# %%
import json
import numpy as np
import pandas as pd
from study import DATA, read, matrix, metrics, fit_predict, eligible
from details import extended
from geo import read_json, inputs, fit, district, add_distances
d = read("MIXED.csv")
report = read_json("report.json")
zones = report["stats"]["districts"]
y = d.price_usd.to_numpy()
print(d.groupby("source").price_usd.agg(["size","median","mean"]).round(2))
print("Все объявления", len(d), "Медиана", np.median(y), "Среднее", y.mean().round(2))
print("Среднее без самой дорогой квартиры", np.sort(y)[:-1].mean().round(2))
# %% [markdown]
# ## 2. Цена и её логарифм
# Сравни одинаковую ошибку в долларах с одинаковым множителем.
# %%
for price in [40000,400000]:
    for guess in [price+20000, price*1.1]:
        print(price, "->", round(guess), "APE %", round(100*abs(guess-price)/price,2),
              "Разность логарифмов",round(np.log(guess/price),4))
# %% [markdown]
# ## 3. Одна часть для проверки
# Модель видит цену только у обучающих строк. Для первого простого прогноза возьмём медиану цен из обучения для каждой квартиры, независимо от её параметров.
# %%
m = matrix(d,zones)
X = m.to_numpy()
test = (d.fold == 1).to_numpy()
# Uytoping участвует только в проверке и поиске аналогов.
train = ~test & eligible(d)
assert set(d.group_id[train]).isdisjoint(d.group_id[test])
print("Обучение",train.sum(),"Проверка",test.sum(),"Размер X",X.shape)
print("Медианный прогноз",metrics(y[test],np.full(test.sum(), np.median(y[train]))))
# %% [markdown]
# ## 4. Обучим четыре модели на одинаковых примерах
# Это один раунд проверки, поэтому числа отличаются от таблицы сайта. Функция fit_predict обучает модель на log(y) и возвращает значения в долларах.
# %%
for alg in ["linear","rf","xgb","cat"]:
    pred, _ = fit_predict(alg,X[train],y[train],X[test])
    print(alg,metrics(y[test],pred))
# %% [markdown]
# ## 5. Соберём прогнозы без утечки по всем пяти частям
# Сравним результат с сохранённым столбцом MIXED_cat. Суффикс full обозначает прогноз модели на всём разрешённом обучающем наборе. Для оценки качества используй столбцы без full.
# %%
oof = np.zeros(len(d))
for k in range(1,6):
    held = (d.fold == k).to_numpy()
    tr = ~held & eligible(d)
    oof[held], _ = fit_predict("cat", X[tr], y[tr], X[held])
saved = read("predictions.csv").set_index("sample_id").loc[d.sample_id]
print("Вне обучения",metrics(y,oof))
print("После полного обучения",metrics(y,saved.MIXED_cat_full.to_numpy()))
print("Максимальное расхождение с архивом, $",abs(oof-saved.MIXED_cat.to_numpy()).max())
# %% [markdown]
# ## 6. Разберём цену с главной страницы
# Включены дополнительные признаки. Подставь другую площадь или этаж и снова выполни этот блок и следующий. В таблице будут только ненулевые члены уравнения регрессии.
# %%
example = pd.DataFrame([dict(district="Чиланзарский район",area=60,rooms=2,
    floor=4,total_floors=9,market="Вторичный рынок",house_type="Кирпичный",repairs="Средний")])
weights=read_json("details.json")["MIXED"]
fields=weights["features"]
row=extended(example,zones).reindex(columns=fields,fill_value=0).iloc[0]
beta=np.array(weights["linear"]["model"])
terms=row.to_numpy()*beta
print(pd.Series(terms,index=fields).loc[terms!=0].round(6))
print("Сумма",terms.sum(),"Цена", np.exp(terms.sum()))
# %% [markdown]
# ## 7. Повторим CatBoost по шагам
# В каждом дереве условие больше порога даёт бит 1. На уровне k этот бит весит 2 в степени k. Предсказания листьев уже содержат шаг обучения.
# %%
tree_model = weights["cat"]["model"]
v = row.to_numpy(dtype=np.float32)
z = tree_model["bias"]
print("База",z,np.exp(z))
for i,(splits,leaves) in enumerate(tree_model["trees"]):
    leaf = 0
    for level,(j,threshold) in enumerate(splits):
        flag = int(float(v[j]) > threshold)
        leaf += flag * (2**level)
        if i==0:
            print(fields[j],round(float(v[j]),5),">",round(threshold,5),flag)
    z += tree_model["scale"] * leaves[leaf]
    if i+1 in (1,2,10,50,100,250):
        print("Дерево",i+1,"лист",leaf,"вклад",round(leaves[leaf],6),"цена",round(np.exp(z),2))
# %% [markdown]
# ## 8. Откуда берутся границы
# Для основного режима возьми прогнозы именно из details_MIXED.csv. В таблице оставлены и две крайние группы ошибок. Границы описывают прошлую выборку.
# %%
check=read("details_MIXED.csv")
ratios=check.price_usd/check.cat
factors=np.quantile(ratios,[0.1,0.9])
print("Множители",factors,"Границы",np.exp(z)*factors)
print(metrics(check.price_usd.to_numpy(),check.cat.to_numpy()))
# %% [markdown]
# ## 9. Сравним две точки в городе
# Для чистого сравнения лучше выбрать две точки одного района. Меняй координаты внутри цикла. В этом опыте отделка и материал стен не используются.
# %%
g=read_json("geo.json")
bounds=read_json("districts.json")
for lat,lon in [(41.281,69.201),(41.291,69.218)]:
    zone=district(lat,lon,bounds)
    if not zone or not g["counts"][zone.removesuffix(" район")]:
        print("Вне покрытия")
        continue
    flat=example.assign(lat=lat,lon=lon,district=zone)
    add_distances(flat,read("poi.csv"))
    print(zone,lat,lon,flat.filter(like="_km").round(3).to_dict("records")[0])
    for tag in ["control","location"]:
        xx=inputs(flat,zones,tag=="location")
        b=g[tag]["coef"]
        price=np.exp(b["bias"]+xx.to_numpy()[0]@np.array([b[k] for k in xx]))
        print(tag,round(price,2))
# %% [markdown]
# ## 10. Повторим пространственную проверку
# В каждой итерации среднее и стандартное отклонение вычисляются только на обучающей части. Присмотрись к блокам 2 и 3. Одинакова ли польза от географии во всех частях города?
# %%
geo_data=read("geo_predictions.csv")
target=geo_data.price_usd.to_numpy()
for tag in ["control","location"]:
    xx=inputs(geo_data,zones,tag=="location")
    oof_geo=np.empty(len(xx))
    for k in range(1,6):
        held=geo_data.block.eq(k)
        assert set(geo_data.tile[held]).isdisjoint(geo_data.tile[~held])
        oof_geo[held],_=fit(xx[~held],target[~held],xx[held])
        print(k,metrics(target[held],oof_geo[held])["mdape"])
    print(tag,metrics(target,oof_geo))
# %% [markdown]
# ## 11. Самостоятельно
# Повтори предыдущий блок, удалив из матрицы location столбец center. Затем убери только metro. Предскажи заранее, изменится ли результат, и объясни итог. Сохрани блоки разбиения неизменными. Если выбираешь вариант по этим результатам, для итоговой оценки собери новую независимую выборку.
