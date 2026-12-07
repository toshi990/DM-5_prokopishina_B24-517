if __package__:
    from .model import OPERATIONS, TERMS, VARIABLES, ranking
else:
    from model import OPERATIONS, TERMS, VARIABLES, ranking


def detail_text(result):
    incident = result["incident"]
    lines = [f"Инцидент: {incident['id']}"]
    if "description" in incident:
        lines.append(incident["description"])
    if "n_total" in incident:
        lines.append(f"Пользователи: всего {incident['n_total']}, затронуто {incident['n_affected']}")
    lines.append(f"Impact = {incident['impact']:.3f}; Urgency = {incident['urgency']:.3f}")
    lines.append(f"Операции: {OPERATIONS[result['operations']]}")
    lines.append("Фаззификация и активация элементарных условий:")
    for variable in VARIABLES:
        values = "; ".join(f"{term.title()}={result['degrees'][variable][term]:.3f}" for term in TERMS)
        lines.append(f"  {variable.title()}: {values}")
    active = [rule["id"] for rule in result["rules"] if rule["alpha"] > 0]
    lines.append("Активированные правила: " + ", ".join(active))
    for rule in result["rules"]:
        lines.append(f"{rule['id']}: alpha={rule['alpha']:.3f}; z={rule['z']:.3f}")
        for step in rule["steps"]:
            lines.append(f"  {step['name']} = {step['operator'].upper()}("
                         f"{step['left']}={step['a']:.3f}, "
                         f"{step['right']}={step['b']:.3f}) = {step['value']:.3f}")
        lines.append(f"  alpha*z={rule['weighted']:.3f}; alpha*z^2={rule['weighted_square']:.3f}; "
                     f"WA={rule['wa_contribution']:.3f}; RMS^2={rule['rms_square_contribution']:.3f}")
    lines.extend([
        f"Сумма alpha = {result['alpha_sum']:.3f}",
        f"Сумма alpha*z = {result['weighted_sum']:.3f}",
        f"Сумма alpha*z^2 = {result['weighted_square_sum']:.3f}",
        f"Priority (WA) = {result['wa']:.3f}",
        f"Priority (RMS) = {result['rms']:.3f}",
    ])
    return "\n".join(lines)


def ranking_text(results, method):
    lines = [f"Очередь по {method.upper()} (по убыванию; равенство: порядок входного файла)",
             "Место  ID        Impact   Urgency   Priority"]
    for place, result in enumerate(ranking(results, method), 1):
        incident = result["incident"]
        lines.append(f"{place:>5}  {incident['id']:<9} {incident['impact']:>7.3f} "
                     f"{incident['urgency']:>8.3f} {result[method]:>10.3f}")
    return "\n".join(lines)


def batch_text(results, config):
    sections = [
        f"Конфигурация: {config.get('name', 'без названия')}",
        f"Операции: {OPERATIONS[config['operations']]}",
        "WA в строке правила = alpha*z / сумма alpha.",
        "RMS^2 в строке правила = alpha*z^2 / сумма alpha.",
        "Сумма вкладов WA даёт WA; корень из суммы вкладов RMS^2 даёт RMS.",
        "Активность проверяется до округления: напечатанное 0.000 может быть положительным.",
    ]
    sections.extend(detail_text(result) for result in results)
    sections.extend(ranking_text(results, method) for method in ("wa", "rms"))
    return "\n\n".join(sections) + "\n"
