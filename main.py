import os
import pandas as pd
from src.config import PANEL_15, COL_ANNOT_MOTHER_ID, COL_ANNOT_MOTHER_PROF
from src.config import COL_ANNOT_FATHER_ID, COL_ANNOT_FATHER_PROF, COL_ANNOT_OFFSPRING_ID
from src.normalization import parse_profile, normalize_marker, clean_allele
from src.verification import check_pair, check_triplet

def main():
    RAW_DATA_PATH = "data/raw/Данные STR.xlsx"
    OUTPUT_PATH = "data/processed/Результаты_STR.xlsx"
    
    os.makedirs("data/processed", exist_ok=True)
    
    # 1. Загрузка
    df_annot = pd.read_excel(RAW_DATA_PATH, sheet_name="аннотация")
    df_offspring = pd.read_excel(RAW_DATA_PATH, sheet_name="профили_потомков")
    df_parents = pd.read_excel(RAW_DATA_PATH, sheet_name="доп_профили_родителей")

    all_records = []

    # 2. Сбор родителей из аннотации
    for _, row in df_annot.iterrows():
        if pd.notna(row.iloc[COL_ANNOT_MOTHER_PROF]):
            all_records.extend(parse_profile(row.iloc[COL_ANNOT_MOTHER_PROF], row.iloc[COL_ANNOT_MOTHER_ID], "Мать"))
        if pd.notna(row.iloc[COL_ANNOT_FATHER_PROF]):
            all_records.extend(parse_profile(row.iloc[COL_ANNOT_FATHER_PROF], row.iloc[COL_ANNOT_FATHER_ID], "Отец"))

    # 3. Сбор доп. родителей
    for _, row in df_parents.iterrows():
        status = "Мать" if "Корова" in str(row.iloc[0]) else "Отец"
        if pd.notna(row.iloc[5]):
            all_records.extend(parse_profile(row.iloc[5], row.iloc[1], status))

    # 4. Сбор потомков
    probe_to_id = dict(zip(df_annot.iloc[:, 1].astype(str).str.strip(), df_annot.iloc[:, COL_ANNOT_OFFSPRING_ID].astype(str).str.strip()))
    for _, row in df_offspring.iterrows():
        probe = str(row.iloc[0]).strip()
        if probe in probe_to_id:
            all_records.append({
                "id": probe_to_id[probe],
                "marker": normalize_marker(row.iloc[1]),
                "allele1": clean_allele(row.iloc[2]),
                "allele2": clean_allele(row.iloc[3]),
                "status": "Потомок"
            })

    df_norm = pd.DataFrame(all_records)
    df_norm['Key'] = df_norm['id'] + "|" + df_norm['marker']
    df_norm = df_norm.drop_duplicates(subset=['Key'], keep='first').reset_index(drop=True)

    # 5. Проверка троек
    results = []
    unique_children = df_norm[df_norm['status'] == 'Потомок']['id'].unique()

    for child_id in unique_children:
        child_row = df_annot[df_annot.iloc[:, COL_ANNOT_OFFSPRING_ID].astype(str) == child_id].iloc[0]
        mom_id = str(child_row.iloc[COL_ANNOT_MOTHER_ID]).strip()
        dad_id = str(child_row.iloc[COL_ANNOT_FATHER_ID]).strip()

        for marker in PANEL_15:
            c = df_norm[(df_norm['id'] == child_id) & (df_norm['marker'] == marker)]
            m = df_norm[(df_norm['id'] == mom_id) & (df_norm['marker'] == marker)]
            f = df_norm[(df_norm['id'] == dad_id) & (df_norm['marker'] == marker)]

            c_a1, c_a2 = (c.iloc[0]['allele1'], c.iloc[0]['allele2']) if len(c) > 0 else ("NA", "NA")
            m_a1, m_a2 = (m.iloc[0]['allele1'], m.iloc[0]['allele2']) if len(m) > 0 else ("NA", "NA")
            f_a1, f_a2 = (f.iloc[0]['allele1'], f.iloc[0]['allele2']) if len(f) > 0 else ("NA", "NA")

            results.append({
                "ID_Потомка": child_id, "ID_Матери": mom_id, "ID_Отца": dad_id, "Маркер": marker,
                "Аллель_П_1": c_a1, "Аллель_П_2": c_a2,
                "Аллель_М_1": m_a1, "Аллель_М_2": m_a2,
                "Аллель_О_1": f_a1, "Аллель_О_2": f_a2,
                "Мать": check_pair(c_a1, c_a2, m_a1, m_a2),
                "Отец": check_pair(c_a1, c_a2, f_a1, f_a2),
                "Тройка": check_triplet((c_a1, c_a2), (m_a1, m_a2), (f_a1, f_a2))
            })

    df_results = pd.DataFrame(results)

    # 6. Сводная
    summary = []
    for child_id in unique_children:
        cd = df_results[df_results['ID_Потомка'] == child_id]
        fail_m = len(cd[cd['Мать'] == "Не подтверждено"])
        fail_f = len(cd[cd['Отец'] == "Не подтверждено"])
        fail_t = len(cd[cd['Тройка'] == "Не подтверждено"])
        
        summary.append({
            "ID_Потомка": child_id,
            "Несовпадений_Мать": fail_m,
            "Несовпадений_Отец": fail_f,
            "Несовпадений_Тройка": fail_t,
            "Заключение_Тройка": "Не подтверждено" if fail_t > 0 else "Подтверждено"
        })
        
    df_summary = pd.DataFrame(summary)

    # 7. Сохранение
    with pd.ExcelWriter(OUTPUT_PATH, engine='openpyxl') as writer:
        df_norm.to_excel(writer, sheet_name="Нормализованная_база", index=False)
        df_results.to_excel(writer, sheet_name="Тройки", index=False)
        df_summary.to_excel(writer, sheet_name="Сводная", index=False)

    print(f"Готово! Файл сохранен в {OUTPUT_PATH}")

if __name__ == "__main__":
    main()