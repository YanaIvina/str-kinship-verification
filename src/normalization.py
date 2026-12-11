import re
import pandas as pd

def normalize_marker(marker: str) -> str:
    """Очищает имя маркера от ведущих нулей и делает Proper Case"""
    if pd.isna(marker):
        return ""
    marker = str(marker).strip()
    cleaned = re.sub(r'([A-Za-zА-Яа-я]+)0+([0-9]+)', r'\1\2', marker)
    return cleaned.capitalize()

def clean_allele(val) -> str:
    """Приводит аллель к строке, заменяет нули и пустоты на NA"""
    if pd.isna(val):
        return "NA"
    val_str = str(val).strip()
    if val_str in ["", "0", "nan", "0.0"]:
        return "NA"
    if val_str.endswith(".0"):
        return val_str[:-2]
    return val_str

def parse_profile(profile_str: str, animal_id: str, status: str) -> list:
    """Разбирает строку профиля на список словарей (ключ-значение)"""
    if pd.isna(profile_str) or str(profile_str).strip() == "":
        return []
    
    records = []
    markers = str(profile_str).split(" - ")
    for m in markers:
        m = m.strip()
        if "_" in m:
            marker_name, alleles = m.split("_")
            marker_norm = normalize_marker(marker_name)
            
            if "/" in alleles:
                a1, a2 = alleles.split("/")
            else:
                a1, a2 = alleles, alleles
            
            records.append({
                "id": str(animal_id).strip(),
                "marker": marker_norm,
                "allele1": clean_allele(a1),
                "allele2": clean_allele(a2),
                "status": status
            })
    return records