def check_pair(child_a1: str, child_a2: str, parent_a1: str, parent_a2: str) -> str:
    """Проверка совместимости пары (потомок - родитель)"""
    if "NA" in [child_a1, child_a2, parent_a1, parent_a2]:
        return "Нет профиля"
    if child_a1 in [parent_a1, parent_a2] or child_a2 in [parent_a1, parent_a2]:
        return "Подтверждено"
    return "Не подтверждено"

def check_triplet(child: tuple, mother: tuple, father: tuple) -> str:
    """Проверка тройки (потомок - мать - отец)"""
    c1, c2 = child
    m1, m2 = mother
    f1, f2 = father
    
    if "NA" in [c1, c2, m1, m2, f1, f2]:
        return "Нет профиля"
        
    cond1 = (c1 in [m1, m2]) and (c2 in [f1, f2])
    cond2 = (c2 in [m1, m2]) and (c1 in [f1, f2])
    
    if cond1 or cond2:
        return "Подтверждено"
    return "Не подтверждено"