import sys
import os

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import pandas as pd
from src.config import PANEL, COL_ANNOT_MOTHER_ID, COL_ANNOT_MOTHER_PROF
from src.config import COL_ANNOT_FATHER_ID, COL_ANNOT_FATHER_PROF, COL_ANNOT_OFFSPRING_ID
from src.normalization import parse_profile, normalize_marker, clean_allele
from src.verification import check_pair, check_triplet

# Приводим панель маркеров к тому же виду, что и профили
PANEL = [normalize_marker(m) for m in PANEL]


def clean_id(val) -> str:
    """Приводит Инв. № к строке, убирает .0 и пробелы"""
    if pd.isna(val):
        return ""
    s = str(val).strip()
    if s.endswith(".0"):
        s = s[:-2]
    return s


def clean_date(val) -> str:
    """Приводит дату к строке YYYY-MM-DD"""
    if pd.isna(val):
        return ""
    if hasattr(val, "strftime"):
        return val.strftime("%Y-%m-%d")
    return str(val).strip()


def allele_pair_key(a1, a2) -> str:
    """Ключ генотипа без учёта порядка аллелей"""
    return "|".join(sorted([str(a1).strip(), str(a2).strip()]))


def parsed_to_record(rec: dict, animal_id: str, status: str) -> dict:
    """
    Приводит запись из parse_profile к колонкам основной таблицы.
    Поддерживает и английские ключи (id/marker/allele1/allele2/status),
    и русские (Инв. №/Маркер/Аллель 1/Аллель 2/Статус).
    """
    return {
        "Инв. №": clean_id(rec.get("Инв. №", rec.get("id", animal_id))),
        "Маркер": rec.get("Маркер", rec.get("marker", "")),
        "Аллель 1": rec.get("Аллель 1", rec.get("allele1", "NA")),
        "Аллель 2": rec.get("Аллель 2", rec.get("allele2", "NA")),
        "Статус": rec.get("Статус", rec.get("status", status)),
    }


def add_parsed_profile(all_records: list, profile, animal_id: str, status: str):
    for rec in parse_profile(profile, animal_id, status):
        all_records.append(parsed_to_record(rec, animal_id, status))


def main():
    RAW_DATA_PATH = "data/raw/Данные STR.xlsx"
    OUTPUT_PATH = "data/processed/Результаты_STR.xlsx"

    os.makedirs("data/processed", exist_ok=True)

    df_annot = pd.read_excel(RAW_DATA_PATH, sheet_name="аннотация")
    df_offspring = pd.read_excel(RAW_DATA_PATH, sheet_name="профили_потомков")
    df_parents = pd.read_excel(RAW_DATA_PATH, sheet_name="доп_профили_родителей")

    all_records = []

    # ----- СБОР ДАННЫХ -----
    # Родители из аннотации
    for _, row in df_annot.iterrows():
        mom_id = clean_id(row.iloc[COL_ANNOT_MOTHER_ID])
        dad_id = clean_id(row.iloc[COL_ANNOT_FATHER_ID])

        if pd.notna(row.iloc[COL_ANNOT_MOTHER_PROF]) and str(row.iloc[COL_ANNOT_MOTHER_PROF]).strip() and mom_id:
            add_parsed_profile(all_records, row.iloc[COL_ANNOT_MOTHER_PROF], mom_id, "Мать")

        if pd.notna(row.iloc[COL_ANNOT_FATHER_PROF]) and str(row.iloc[COL_ANNOT_FATHER_PROF]).strip() and dad_id:
            add_parsed_profile(all_records, row.iloc[COL_ANNOT_FATHER_PROF], dad_id, "Отец")

    # Доп. родители
    for _, row in df_parents.iterrows():
        status = "Мать" if "Корова" in str(row.iloc[0]) else "Отец"
        parent_id = clean_id(row.iloc[1])
        if pd.notna(row.iloc[5]) and str(row.iloc[5]).strip() and parent_id:
            add_parsed_profile(all_records, row.iloc[5], parent_id, status)

    # Потомки
    probe_to_id = {
        str(probe).strip(): clean_id(animal_id)
        for probe, animal_id in zip(df_annot.iloc[:, 1], df_annot.iloc[:, COL_ANNOT_OFFSPRING_ID])
    }

    for _, row in df_offspring.iterrows():
        probe = str(row.iloc[0]).strip()
        if probe in probe_to_id:
            all_records.append({
                "Инв. №": probe_to_id[probe],
                "Маркер": normalize_marker(row.iloc[1]),
                "Аллель 1": clean_allele(row.iloc[2]),
                "Аллель 2": clean_allele(row.iloc[3]),
                "Статус": "Потомок"
            })

    df_norm = pd.DataFrame(all_records)

    if df_norm.empty:
        df_norm = pd.DataFrame(columns=["Инв. №", "Маркер", "Аллель 1", "Аллель 2", "Статус"])

    df_norm["Инв. №"] = df_norm["Инв. №"].apply(clean_id)
    df_norm["Ключ"] = df_norm["Инв. №"] + "|" + df_norm["Маркер"]

    # ----- ПРОВЕРКА НА ПРОТИВОРЕЧИЯ -----
    df_norm["_Пара аллелей"] = df_norm.apply(
        lambda r: allele_pair_key(r["Аллель 1"], r["Аллель 2"]), axis=1
    )

    contradictions = []

    # Один Инв. № + один Маркер, но разные пары аллелей
    grouped = df_norm.groupby(["Инв. №", "Маркер"])["_Пара аллелей"].nunique()
    bad_marker_keys = grouped[grouped > 1].index.tolist()

    for inv_id, marker in bad_marker_keys:
        block = df_norm[(df_norm["Инв. №"] == inv_id) & (df_norm["Маркер"] == marker)].copy()
        block["Причина"] = "Разные аллели у одного Инв. № и Маркера"
        contradictions.append(block)

    # Один Инв. № с разными статусами (например, Потомок и Мать)
    status_grouped = df_norm.groupby("Инв. №")["Статус"].nunique()
    bad_status_ids = status_grouped[status_grouped > 1].index.tolist()

    for inv_id in bad_status_ids:
        block = df_norm[df_norm["Инв. №"] == inv_id].copy()
        block["Причина"] = "Конфликт статусов у одного Инв. №"
        contradictions.append(block)

    bad_keys = set()

    if contradictions:
        df_contradictions = pd.concat(contradictions).drop_duplicates()
        print(f"⚠️ Найдено противоречивых строк: {len(df_contradictions)}. Они будут удалены из анализа.")

        # Удаляем только те ключи Инв. № + Маркер, которые противоречивы
        bad_keys = set(zip(df_contradictions["Инв. №"], df_contradictions["Маркер"]))

        mask_bad_key = df_norm.apply(
            lambda r: (r["Инв. №"], r["Маркер"]) in bad_keys, axis=1
        )
        df_norm = df_norm[~mask_bad_key].copy()
    else:
        df_contradictions = pd.DataFrame(
            columns=[
                "Инв. №", "Маркер", "Аллель 1", "Аллель 2", "Статус",
                "Ключ", "_Пара аллелей", "Причина"
            ]
        )
        print("Противоречий не найдено.")

    # После удаления противоречий убираем обычные полные дубли
    df_norm = df_norm.drop_duplicates(subset=["Ключ"], keep="first")
    df_norm = df_norm.drop(columns=["_Пара аллелей"]).reset_index(drop=True)

    # ----- ПРОВЕРКА ТРОЕК -----
    results = []

    annot_offspring_ids = df_annot.iloc[:, COL_ANNOT_OFFSPRING_ID].apply(clean_id)
    unique_children = annot_offspring_ids[annot_offspring_ids != ""].drop_duplicates().tolist()

    for child_id in unique_children:
        child_rows = df_annot[annot_offspring_ids == child_id]
        if len(child_rows) == 0:
            continue
        child_row = child_rows.iloc[0]

        mom_id = clean_id(child_row.iloc[COL_ANNOT_MOTHER_ID])
        dad_id = clean_id(child_row.iloc[COL_ANNOT_FATHER_ID])

        for marker in PANEL:
            c = df_norm[(df_norm["Инв. №"] == child_id) & (df_norm["Маркер"] == marker)]
            m = df_norm[(df_norm["Инв. №"] == mom_id) & (df_norm["Маркер"] == marker)]
            f = df_norm[(df_norm["Инв. №"] == dad_id) & (df_norm["Маркер"] == marker)]

            c_a1, c_a2 = (c.iloc[0]["Аллель 1"], c.iloc[0]["Аллель 2"]) if len(c) > 0 else ("NA", "NA")
            m_a1, m_a2 = (m.iloc[0]["Аллель 1"], m.iloc[0]["Аллель 2"]) if len(m) > 0 else ("NA", "NA")
            f_a1, f_a2 = (f.iloc[0]["Аллель 1"], f.iloc[0]["Аллель 2"]) if len(f) > 0 else ("NA", "NA")

            results.append({
                "Инв. № потомка": child_id,
                "Инв. № матери": mom_id,
                "Инв. № отца": dad_id,
                "Маркер": marker,
                "Аллель 1 (потомок)": c_a1,
                "Аллель 2 (потомок)": c_a2,
                "Аллель 1 (мать)": m_a1,
                "Аллель 2 (мать)": m_a2,
                "Аллель 1 (отец)": f_a1,
                "Аллель 2 (отец)": f_a2,
                "Мать": check_pair(c_a1, c_a2, m_a1, m_a2),
                "Отец": check_pair(c_a1, c_a2, f_a1, f_a2),
                "Тройка": check_triplet((c_a1, c_a2), (m_a1, m_a2), (f_a1, f_a2))
            })

    df_results = pd.DataFrame(results)

    # ----- СВОДНАЯ -----
    summary = []
    for child_id in unique_children:
        cd = df_results[df_results["Инв. № потомка"] == child_id]

        fail_m = len(cd[cd["Мать"] == "Не подтверждено"])
        fail_f = len(cd[cd["Отец"] == "Не подтверждено"])
        fail_t = len(cd[cd["Тройка"] == "Не подтверждено"])

        ok_m = len(cd[cd["Мать"] == "Подтверждено"])
        ok_f = len(cd[cd["Отец"] == "Подтверждено"])
        ok_t = len(cd[cd["Тройка"] == "Подтверждено"])

        if fail_m > 0: concl_m = "Не подтверждено"
        elif ok_m > 0: concl_m = "Подтверждено"
        else: concl_m = "Нет профиля"

        if fail_f > 0: concl_f = "Не подтверждено"
        elif ok_f > 0: concl_f = "Подтверждено"
        else: concl_f = "Нет профиля"

        if fail_t > 0: concl_t = "Не подтверждено"
        elif ok_t > 0: concl_t = "Подтверждено"
        else: concl_t = "Нет профиля"

        summary.append({
            "Инв. № потомка": child_id,
            "Заключение по матери": concl_m,
            "Заключение по отцу": concl_f,
            "Заключение по тройке": concl_t,
            "Несовместимостей с матерью": fail_m,
            "Несовместимостей с отцом": fail_f,
            "Несовместимостей в тройке": fail_t
        })

    df_summary = pd.DataFrame(summary)

    # ----- ОПИСЬ -----
    animals = []

    for _, row in df_annot.iterrows():
        off_id = clean_id(row.iloc[COL_ANNOT_OFFSPRING_ID])
        mom_id = clean_id(row.iloc[COL_ANNOT_MOTHER_ID])
        dad_id = clean_id(row.iloc[COL_ANNOT_FATHER_ID])

        if off_id:
            animals.append({
                "Инв. №": off_id,
                "Кличка": str(row.iloc[3]) if pd.notna(row.iloc[3]) else "",
                "Дата рождения": clean_date(row.iloc[4]),
                "Статус": "Потомок",
                "Код пробы": row.iloc[1] if pd.notna(row.iloc[1]) else "—",
                "Источник": "Аннотация"
            })
        if mom_id:
            animals.append({
                "Инв. №": mom_id,
                "Кличка": str(row.iloc[7]) if pd.notna(row.iloc[7]) else "",
                "Дата рождения": clean_date(row.iloc[8]),
                "Статус": "Мать",
                "Код пробы": "—",
                "Источник": "Аннотация"
            })
        if dad_id:
            animals.append({
                "Инв. №": dad_id,
                "Кличка": str(row.iloc[12]) if pd.notna(row.iloc[12]) else "",
                "Дата рождения": clean_date(row.iloc[13]),
                "Статус": "Отец",
                "Код пробы": "—",
                "Источник": "Аннотация"
            })

    for _, row in df_parents.iterrows():
        status = "Мать" if "Корова" in str(row.iloc[0]) else "Отец"
        parent_id = clean_id(row.iloc[1])
        if parent_id:
            animals.append({
                "Инв. №": parent_id,
                "Кличка": str(row.iloc[2]) if pd.notna(row.iloc[2]) else "",
                "Дата рождения": clean_date(row.iloc[3]),
                "Статус": status,
                "Код пробы": "—",
                "Источник": "Доп. профили"
            })

    df_inventory = pd.DataFrame(animals)
    df_inventory = df_inventory.drop_duplicates(subset=["Инв. №"], keep="first").reset_index(drop=True)

    panel_markers = set(PANEL)
    all_markers = set(df_norm["Маркер"].dropna().unique())
    extra_markers = sorted(all_markers - panel_markers)

    panel_count = []
    total_count = []
    extra_list = []
    problems = []

    for _, row in df_inventory.iterrows():
        animal_id = row["Инв. №"]
        animal_data = df_norm[df_norm["Инв. №"] == animal_id]

        panel_data = animal_data[animal_data["Маркер"].isin(panel_markers)]
        valid_panel = panel_data[
            (panel_data["Аллель 1"] != "NA") & (panel_data["Аллель 2"] != "NA")
        ]
        panel_count.append(len(valid_panel))

        valid_all = animal_data[
            (animal_data["Аллель 1"] != "NA") & (animal_data["Аллель 2"] != "NA")
        ]
        total_count.append(len(valid_all))

        animal_extra = sorted(set(animal_data["Маркер"]) & set(extra_markers))
        extra_list.append(", ".join(animal_extra) if animal_extra else "—")

        has_na = (
            (panel_data["Аллель 1"] == "NA") | (panel_data["Аллель 2"] == "NA")
        ).any()

        if has_na or len(panel_data) < len(panel_markers):
            problems.append("Есть NA / пропуски в панели")
        else:
            problems.append("OK")

    df_inventory[f"Маркеров панели (из {len(panel_markers)})"] = panel_count
    df_inventory["Всего маркеров в профиле"] = total_count
    df_inventory["Доп. маркеры"] = extra_list
    df_inventory["Проблемы в данных"] = problems

    # ----- СОХРАНЕНИЕ В EXCEL -----
    with pd.ExcelWriter(OUTPUT_PATH, engine="openpyxl") as writer:
        df_norm.to_excel(writer, sheet_name="Нормализованная_база", index=False)
        df_results.to_excel(writer, sheet_name="Тройки", index=False)
        df_summary.to_excel(writer, sheet_name="Сводная", index=False)
        df_inventory.to_excel(writer, sheet_name="Опись", index=False)
        df_contradictions.to_excel(writer, sheet_name="Противоречия", index=False)

    print(f"Результат сохранён в {OUTPUT_PATH}")


if __name__ == "__main__":
    main()